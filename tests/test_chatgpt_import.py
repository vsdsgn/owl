import unittest
from workledger.chatgpt_import import import_conversation

class ChatGPTImportTests(unittest.TestCase):
    def fixture(self, content_type='text', parts=None):
        if parts is None: parts = ['Hello']
        return [{'id':'conv-1','current_node':'b','mapping':{
            'root':{'parent':None,'message':None},
            'a':{'parent':'root','message':{'author':{'role':'user'},'content':{'content_type':content_type,'parts':parts}}},
            'b':{'parent':'a','message':{'author':{'role':'assistant'},'content':{'content_type':'text','parts':['Hi']}}},
            'alternate':{'parent':'root','message':{'author':{'role':'user'},'content':{'content_type':'text','parts':['Different branch']}}},
        }}]
    def test_selected_branch_only(self):
        env, report = import_conversation(self.fixture(), 'conv-1', 'Continue')
        self.assertEqual([m['content'] for m in env['messages']], ['Hello','Hi'])
        self.assertFalse(report['other_branches_included'])
    def test_rejects_nontext(self):
        with self.assertRaises(ValueError): import_conversation(self.fixture('multimodal_text'), 'conv-1', 'Continue')
        with self.assertRaises(ValueError): import_conversation(self.fixture(parts=[{'image':'x'}]), 'conv-1', 'Continue')
    def test_rejects_incomplete_assistant_status_or_end_turn(self):
        from workledger.chatgpt_import import audit_conversation
        cases = [
            {'status': 'in_progress'},
            {'status': 'finished_incomplete'},
            {'status': 'failed'},
            {'status': 'unknown_state'},
            {'end_turn': False},
            {'end_turn': 0},
        ]
        for fields in cases:
            with self.subTest(fields=fields):
                fixture = self.fixture()
                fixture[0]['mapping']['b']['message'].update(fields)
                report = audit_conversation(fixture, 'conv-1')
                self.assertFalse(report['selected_text_importable'])
                self.assertEqual(report['rejected_selected_messages'], 1)
                self.assertIn('unsupported_selected_messages_block_import',
                              report['warnings'])
                with self.assertRaisesRegex(ValueError, 'unsupported text messages'):
                    import_conversation(fixture, 'conv-1', 'Continue')

    def test_completed_assistant_markers_accepted_without_claiming_native_state(self):
        for status in ('finished_successfully', 'completed'):
            fixture = self.fixture()
            fixture[0]['mapping']['b']['message'].update({
                'status':status, 'end_turn':True})
            envelope, report = import_conversation(fixture, 'conv-1', 'Continue')
            self.assertEqual(envelope['messages'][-1]['content'], 'Hi')
            self.assertIn('status', report['unpreserved_field_names']['messages'])
            self.assertIn('end_turn', report['unpreserved_field_names']['messages'])
            self.assertFalse(report['entire_source_lossless'])

    def test_official_conversation_id_alias_and_ambiguous_ids(self):
        from workledger.chatgpt_import import list_conversations
        fixture = self.fixture()
        fixture[0]["conversation_id"] = fixture[0].pop("id")
        self.assertEqual(
            list_conversations(fixture)["conversations"][0]["id"], "conv-1")
        env, _ = import_conversation(fixture, "conv-1", "Continue")
        self.assertEqual(len(env["messages"]), 2)
        fixture[0]["id"] = "different"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            import_conversation(fixture, "conv-1", "Continue")
        with self.assertRaisesRegex(ValueError, "conflicting"):
            list_conversations(fixture)

    def test_missing_id(self):
        with self.assertRaises(ValueError): import_conversation(self.fixture(), 'missing', 'Continue')
    def test_cycle(self):
        data = self.fixture()
        data[0]['mapping']['a']['parent'] = 'b'
        with self.assertRaises(ValueError): import_conversation(data, 'conv-1', 'Continue')

class AuditTests(unittest.TestCase):
    def test_metadata_and_branch_losses_are_reported(self):
        from workledger.chatgpt_import import audit_conversation
        fixture = ChatGPTImportTests().fixture()
        fixture[0]['title'] = 'Private title'
        report = audit_conversation(fixture, 'conv-1')
        self.assertEqual(report['unselected_message_nodes'], 1)
        self.assertIn('other_conversation_branches_not_imported', report['warnings'])
        self.assertIn('nontext_metadata_not_preserved', report['warnings'])
        self.assertNotIn('Private title', str(report))
    def test_rejects_nontext_selected(self):
        from workledger.chatgpt_import import audit_conversation
        fixture = ChatGPTImportTests().fixture(content_type='multimodal_text')
        report = audit_conversation(fixture, 'conv-1')
        self.assertEqual(report['rejected_selected_messages'], 1)
        self.assertFalse(report['selected_text_importable'])

class ListTests(unittest.TestCase):
    def test_default_omits_titles_and_bodies(self):
        from workledger.chatgpt_import import list_conversations
        fixture = ChatGPTImportTests().fixture()
        fixture[0]['title'] = 'Secret project'
        report = list_conversations(fixture)
        self.assertEqual(report['count'], 1)
        self.assertEqual(report['conversations'][0]['id'], 'conv-1')
        self.assertNotIn('Secret project', str(report))
        self.assertNotIn('Hello', str(report))
        self.assertEqual(list_conversations(fixture, include_titles=True)['conversations'][0]['title'], 'Secret project')
    def test_duplicate_ids_refused(self):
        from workledger.chatgpt_import import list_conversations
        fixture = ChatGPTImportTests().fixture()
        with self.assertRaises(ValueError): list_conversations(fixture + fixture)
