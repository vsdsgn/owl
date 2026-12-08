# OWL encrypted backup / restore

## Recommended local workflow

Install OWL with its optional AES-GCM dependency (Python 3.11+):

```sh
python3 -m pip install -e '.[secure]'
owl sessions scan --project /path/to/project
owl backup --project /path/to/project --goal 'Continue this project' --acknowledge-private-history --output /private/project.owlsealed
owl verify-backup /private/project.owlsealed
owl restore /private/project.owlsealed --to codex --destination /new/clean-workspace
```

The command prompts for a passphrase twice during backup and once for verification/restoration; the passphrase must be at least 16 characters and never appears in command arguments, environment variables or OWL logs. **Keep it in a password manager. There is no OWL password reset.**

## Encryption and limits

- Final file extension `.owlsealed` is a versioned OWL encrypted container, distinct from the plaintext `.owltransfer` and `.owlproject` formats.
- Uses **AES-256-GCM authenticated encryption** with a unique random 12-byte nonce, plus scrypt password KDF (N=32768, r=8, p=1, unique 16-byte salt). Header fields are authenticated as AEAD associated data.
- The verifier authenticates the ciphertext with the passphrase and independently validates the nested OWL project/session archive. `--header-only` checks only structure, **not authenticity**.
- Wrong password, tampered ciphertext or header, unsafe member names, stale/invalid nested OWL receipts or existing destination fail closed.
- The published `.owlsealed` file is owner-readable only (`0600`) and never overwritten. Output is a **fresh** target directory, not native agent session resumption.
- Both project contents and redacted visible history may contain sensitive material. The encrypted file is private; a decrypted import directory is **plaintext** and must remain in a trusted workspace.
- **Important current limitation:** OWL stages plaintext temporarily inside an owner-only (`0700`) local directory during encryption, verification and restore, then deletes it. Deletion does **not guarantee forensic erasure** from an SSD, swap, snapshots or backups. Do not treat this as diskless encryption. A future release should use an in-memory streaming pipeline.
- Plaintext `owl export --with-history ...owltransfer` is still supported for compatibility, but it is **not appropriate for unattended backups, syncing to Vault/cloud or transferring via untrusted channels**. Prefer `owl backup`.
- Archive confidentiality depends on passphrase strength; a weak human password is vulnerable to offline guessing even with scrypt. There is no remote key escrow, password recovery or automatic upload.

## Paperclip

OWL's Paperclip integration remains a bounded, separate process adapter. It does not automatically call `owl backup`, schedule encrypted exports, store decryption passwords, or grant access to personal histories. Paperclip-controlled encrypted backups will require an approved secret broker/keychain and separate Board authorization. Existing Asya Paperclip services were not modified by the encrypted backup feature.

## Validation

Dedicated `tests/test_secure_backup.py` exercises round-trip restore, random salt/nonce, wrong password, tampered data/header, weak passwords, missing user acknowledgement, owner-only file mode, no-overwrite behavior and interactive CLI password entry. The optional `secure` dependency is required for running these tests; environments without it explicitly skip encryption tests.
