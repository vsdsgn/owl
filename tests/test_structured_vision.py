"""Image-bearing OWL event graph -> four inert provider-native API shapes."""
import base64
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.portable import canonical, digest
from workledger.structured_history import pack_history, inspect_history
from workledger.structured_vision import (
    image_request, publish_image_request, verify_image_request,
)
from tests.test_structured_history import fixture, setup_source

PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4//8/AwAI/AL+QjkTHAAAAABJRU5ErkJggg==')
MODELS = {'openai':'mock-gpt', 'openrouter':'mock/gpt',
          'anthropic':'mock-claude', 'gemini':'mock-gemini'}
CLI = [sys.executable, '-m', 'workledger.structured_cli']


def vision_fixture(*, branch=False):
    sha = digest(PNG)
    events = [
        {'id':'m1', 'parent_id':None, 'kind':'message', 'role':'user',
         'parts':[{'type':'text','text':'Look at this 1px photo.'},
                  {'type':'asset','sha256':sha},
                  {'type':'text','text':'What color?'}]},
        {'id':'m2', 'parent_id':'m1', 'kind':'message', 'role':'assistant',
         'parts':[{'type':'text','text':'Synthetic reply.'}]},
    ]
    if branch:
        events += [
            {'id':'alt', 'parent_id':'m1', 'kind':'message', 'role':'assistant',
             'parts':[{'type':'text','text':'This is a different branch.'}]},
            {'id':'call', 'parent_id':'alt', 'kind':'tool_call', 'call_id':'cid-1',
             'tool_name':'shell', 'arguments':{'command':'SYNTHETIC_DO_NOT_EXECUTE'}},
            {'id':'res', 'parent_id':'call', 'kind':'tool_result', 'call_id':'cid-1',
             'status':'completed', 'output':{'stdout':'synthetic'}}]
    graph = {'schema':'owl-structured-history-1',
             'session_id':'test-session', 'source':'synthetic-media-test',
             'goal':'Continue while preserving the image.',
             'events':events, 'active_head':'m2',
             'assets':[{'sha256':sha, 'media_type':'image/png'}]}
    return graph, {sha:PNG}


class StructuredVisionTests(unittest.TestCase):
    def test_project_same_image_and_order_to_four_providers_without_inference(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source, assets=setup_source(root,*vision_fixture())
            archive=root/'session.owlpack'
            pack_history(source,assets,archive)
            for provider,model in MODELS.items():
                with self.subTest(provider=provider):
                    req,receipt=image_request(archive,provider,model,max_output_tokens=48)
                    self.assertFalse(req['network_permitted'])
                    self.assertFalse(req['tool_replay_permitted'])
                    self.assertEqual(receipt['unselected_branch_events'],0)
                    self.assertEqual(receipt['media_types_projected'],['image/png'])
                    if provider in ('openai','openrouter','anthropic'):
                        content=req['body']['messages'][0]['content']
                        self.assertEqual(content[0]['text'],'Look at this 1px photo.')
                        self.assertEqual(content[2]['text'],'What color?')
                        self.assertIn('Continue this OWL task:',
                                      req['body']['messages'][-1]['content'][-1]['text'])
                        if provider=='anthropic':
                            image=content[1]['source']['data']
                            self.assertEqual(content[1]['type'],'image')
                            self.assertEqual(content[1]['source']['media_type'],'image/png')
                        else:
                            image=content[1]['image_url']['url'].split(',')[1]
                            self.assertEqual(content[1]['type'],'image_url')
                    else:
                        contents=req['body']['contents'][0]['parts']
                        self.assertEqual(contents[0]['text'],'Look at this 1px photo.')
                        image=contents[1]['inlineData']['data']
                        self.assertEqual(contents[1]['inlineData']['mimeType'],'image/png')
                        self.assertEqual(contents[2]['text'],'What color?')
                        self.assertIn('Continue this OWL task:',req['body']['contents'][-1]['parts'][-1]['text'])
                    self.assertEqual(base64.b64decode(image),PNG)

    def test_anthropic_and_gemini_reject_assistant_first_with_or_without_system(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for with_system in (False, True):
                graph, assets = vision_fixture()
                graph['events'][0]['role'] = 'assistant'
                graph['events'][0]['parts'] = [
                    {'type': 'text', 'text': 'An orphaned assistant reply.'}]
                graph['events'][1]['role'] = 'user'
                graph['events'][1]['parts'] = [
                    {'type': 'text', 'text': 'What is in this image?'},
                    {'type': 'asset', 'sha256': digest(PNG)}]
                if with_system:
                    graph['events'].insert(0, {
                        'id': 's0', 'parent_id': None, 'kind': 'message',
                        'role': 'system',
                        'parts': [{'type': 'text', 'text': 'Be concise.'}]})
                    graph['events'][1]['parent_id'] = 's0'
                source, store = setup_source(root, graph, assets)
                archive = root / ('assistant-first-system.owlpack'
                                  if with_system else 'assistant-first.owlpack')
                pack_history(source, store, archive)
                for provider in ('anthropic', 'gemini'):
                    with self.subTest(provider=provider, with_system=with_system):
                        with self.assertRaisesRegex(ValueError,
                                                    'first dialogue turn must be user'):
                            image_request(archive, provider, MODELS[provider])

    def test_anthropic_and_gemini_keep_valid_system_then_user_sequence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            graph, assets = vision_fixture()
            graph['events'].insert(0, {
                'id': 's0', 'parent_id': None, 'kind': 'message',
                'role': 'system',
                'parts': [{'type': 'text', 'text': 'Be concise.'}]})
            graph['events'][1]['parent_id'] = 's0'
            source, store = setup_source(root, graph, assets)
            archive = root / 'valid-system-user.owlpack'
            pack_history(source, store, archive)
            for provider in ('anthropic', 'gemini'):
                with self.subTest(provider=provider):
                    request, _ = image_request(archive, provider, MODELS[provider])
                    if provider == 'anthropic':
                        self.assertEqual(request['body']['system'], 'Be concise.')
                        self.assertEqual(request['body']['messages'][0]['role'], 'user')
                    else:
                        self.assertEqual(request['body']['systemInstruction'],
                                         {'parts': [{'text': 'Be concise.'}]})
                        self.assertEqual(request['body']['contents'][0]['role'], 'user')

    def test_unselected_branch_requires_explicit_loss_and_remains_in_archive(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source,assets=setup_source(root,*vision_fixture(branch=True))
            archive=root/'session.owlpack'
            pack_history(source,assets,archive)
            with self.assertRaisesRegex(ValueError,'allow-branch-selection'):
                image_request(archive,'openai','mock-gpt')
            req,loss=image_request(archive,'anthropic','mock-claude',
                                   allow_branch_selection=True)
            self.assertEqual(loss['unselected_branch_events'],3)
            self.assertTrue(loss['branch_selection_explicitly_allowed'])
            self.assertFalse(loss['tool_state_transferred'])
            self.assertNotIn('SYNTHETIC_DO_NOT_EXECUTE',json.dumps(req))
            publish_image_request(archive,'anthropic','mock-claude',
                                  root/'published',allow_branch_selection=True)
            proof=verify_image_request(root/'published')
            self.assertEqual(proof['unselected_branch_events'],3)
            source_graph,_,_=inspect_history(root/'published'/'source.owlpack')
            self.assertEqual(len(source_graph['events']),5)
            self.assertEqual(source_graph['events'][-2]['arguments']['command'],
                             'SYNTHETIC_DO_NOT_EXECUTE')

    def test_selected_path_with_tools_cannot_be_implicitly_discarded(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            history,assets=fixture()
            source,store=setup_source(root,history,assets)
            pack_history(source,store,root/'session.owlpack')
            with self.assertRaisesRegex(ValueError,'tool calls/results'):
                image_request(root/'session.owlpack','openrouter','mock/model',
                              allow_branch_selection=True)

    def test_audio_pdf_and_media_signature_mismatch_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            history,assets=fixture()
            source,store=setup_source(root,history,assets)
            pack_history(source,store,root/'session.owlpack')
            with self.assertRaisesRegex(ValueError,'tool calls/results'):
                image_request(root/'session.owlpack','gemini','mock-gemini',allow_branch_selection=True)
            bad,assets=vision_fixture()
            bad['assets'][0]['media_type']='audio/wav'
            src,folder=setup_source(root,bad,assets)
            pack_history(src,folder,root/'audio.owlpack')
            with self.assertRaisesRegex(ValueError,'signature'):
                image_request(root/'audio.owlpack','gemini','mock-gemini')
            bad,assets=vision_fixture()
            bad['assets'][0]['media_type']='image/jpeg'
            src,folder=setup_source(root,bad,assets)
            pack_history(src,folder,root/'wrong-mime.owlpack')
            with self.assertRaisesRegex(ValueError,'signature'):
                image_request(root/'wrong-mime.owlpack','openai','mock-gpt')

    def test_pdf_projection_for_anthropic_and_gemini_and_explicit_rejection_elsewhere(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            pdf=b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF\n'
            sha=digest(pdf)
            graph, _=vision_fixture()
            graph['assets']=[{'sha256':sha,'media_type':'application/pdf'}]
            graph['events'][0]['parts'][1]['sha256']=sha
            src,store=setup_source(root,graph,{sha:pdf})
            archive=root/'pdf.owlpack'
            pack_history(src,store,archive)
            for provider in ('anthropic','gemini'):
                with self.subTest(provider=provider):
                    request, report=image_request(archive,provider,MODELS[provider])
                    self.assertEqual(report['media_types_projected'],['application/pdf'])
                    if provider=='anthropic':
                        item=request['body']['messages'][0]['content'][1]
                        self.assertEqual(item['type'],'document')
                        self.assertEqual(item['source']['media_type'],'application/pdf')
                        encoded=item['source']['data']
                    else:
                        item=request['body']['contents'][0]['parts'][1]['inlineData']
                        self.assertEqual(item['mimeType'],'application/pdf')
                        encoded=item['data']
                    self.assertEqual(base64.b64decode(encoded),pdf)
            for provider in ('openai','openrouter'):
                with self.subTest(provider=provider), self.assertRaisesRegex(ValueError,'unsupported media'):
                    image_request(archive,provider,MODELS[provider])

    def test_audio_wav_and_mp3_projection_for_gemini_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            cases=[('audio/wav', b'RIFF'+b'\x00'*4+b'WAVE'+b'OWL_SYNTHETIC_AUDIO'),
                   ('audio/mp3', b'ID3'+b'OWL_SYNTHETIC_MP3'),
                   ('audio/mpeg', b'\xff\xfb'+b'OWL_SYNTHETIC_MP3_FRAME')]
            for index,(media,raw) in enumerate(cases):
                with self.subTest(media=media):
                    sha=digest(raw)
                    graph,_=vision_fixture()
                    graph['assets']=[{'sha256':sha,'media_type':media}]
                    graph['events'][0]['parts'][1]['sha256']=sha
                    source,store=setup_source(root,graph,{sha:raw})
                    archive=root/('audio'+str(index)+'.owlpack')
                    pack_history(source,store,archive)
                    request,report=image_request(archive,'gemini',MODELS['gemini'])
                    item=request['body']['contents'][0]['parts'][1]['inlineData']
                    self.assertEqual(item['mimeType'],media)
                    self.assertEqual(base64.b64decode(item['data']),raw)
                    self.assertEqual(report['media_types_projected'],[media])
                    for provider in ('openai','openrouter','anthropic'):
                        with self.subTest(provider=provider), self.assertRaisesRegex(ValueError,'unsupported media'):
                            image_request(archive,provider,MODELS[provider])

    def test_small_video_mp4_for_gemini_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            video=b'\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom'
            sha=digest(video)
            graph,_=vision_fixture()
            graph['assets']=[{'sha256':sha,'media_type':'video/mp4'}]
            graph['events'][0]['parts'][1]['sha256']=sha
            source,store=setup_source(root,graph,{sha:video})
            archive=root/'video.owlpack'
            pack_history(source,store,archive)
            req,report=image_request(archive,'gemini',MODELS['gemini'])
            part=req['body']['contents'][0]['parts'][1]['inlineData']
            self.assertEqual(part['mimeType'],'video/mp4')
            self.assertEqual(base64.b64decode(part['data']),video)
            self.assertEqual(report['media_types_projected'],['video/mp4'])
            for provider in ('openai','openrouter','anthropic'):
                with self.subTest(provider=provider), self.assertRaisesRegex(ValueError,'unsupported media'):
                    image_request(archive,provider,MODELS[provider])
            bad=copy.deepcopy(graph)
            corrupted=b'NOT_AN_MP4'
            corrupted_sha=digest(corrupted)
            bad['assets'][0]['sha256']=corrupted_sha
            bad['events'][0]['parts'][1]['sha256']=corrupted_sha
            fake={corrupted_sha: corrupted}
            source,store=setup_source(root,bad,fake)
            bad_archive=root/'fake-video.owlpack'
            pack_history(source,store,bad_archive)
            with self.assertRaisesRegex(ValueError,'signature'):
                image_request(bad_archive,'gemini',MODELS['gemini'])

    def test_media_projector_cli_aliases_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            pdf=b'%PDF-1.4\n%%EOF\n'
            sha=digest(pdf)
            graph,_=vision_fixture()
            graph['assets']=[{'sha256':sha,'media_type':'application/pdf'}]
            graph['events'][0]['parts'][1]['sha256']=sha
            source,store=setup_source(root,graph,{sha:pdf})
            archive=root/'session.owlpack'
            pack_history(source,store,archive)
            env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            for command in (CLI+['project-media',str(archive),'anthropic','mock-claude',str(root/'prepared')],
                            CLI+['verify-media',str(root/'prepared')]):
                result=subprocess.run(command,capture_output=True,text=True,env=env)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertFalse(json.loads(result.stdout)['network_permitted'])
                self.assertNotIn(base64.b64encode(pdf).decode(),result.stdout+result.stderr)

    def test_published_request_checksums_no_clobber_symlink_and_private_status(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src,store=setup_source(root,*vision_fixture())
            pack_history(src,store,root/'session.owlpack')
            target=root/'prepared'
            done=publish_image_request(root/'session.owlpack','openrouter','mock/model',
                                       target)
            self.assertEqual(done['provider_calls_made'],0)
            self.assertEqual(verify_image_request(target)['status'],'verified')
            self.assertEqual((target/'request.json').stat().st_mode & 0o077,0)
            with self.assertRaises(FileExistsError):
                publish_image_request(root/'session.owlpack','openrouter','mock/model',target)
            request=target/'request.json'
            original=request.read_bytes()
            request.write_bytes(original+b' ')
            with self.assertRaisesRegex(ValueError,'digest mismatch'):
                verify_image_request(target)
            request.write_bytes(original)
            new_file=root/'sequestered.json'
            request.rename(new_file)
            request.symlink_to(new_file)
            with self.assertRaisesRegex(ValueError,'unsafe'):
                verify_image_request(target)

    def test_cli_returns_metadata_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src,store=setup_source(root,*vision_fixture())
            archive=root/'session.owlpack'
            pack_history(src,store,archive)
            env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            for command in (CLI+['project-images',str(archive),'gemini','mock-gemini',str(root/'prepared')],
                            CLI+['verify-images',str(root/'prepared')]):
                result=subprocess.run(command,capture_output=True,text=True,env=env)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertNotIn(base64.b64encode(PNG).decode(),result.stdout+result.stderr)
                self.assertFalse(json.loads(result.stdout)['network_permitted'])


if __name__=='__main__':
    unittest.main()
