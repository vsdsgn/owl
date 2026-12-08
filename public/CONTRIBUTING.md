# Contributing

1. Discuss source/destination format and supported capabilities in an issue.
2. Use synthetic data only. Never commit user conversations, accounts or keys.
3. Reject unsupported tools, roles, media and metadata rather than guessing.
4. Add tests for valid, malformed, truncated and tampered input.
5. Run `python3 -m unittest discover -s tests -q` and `owl doctor`.
6. Keep exported request generation offline and preserve loss receipts.
7. Submit a PR with compatibility notes and reproducible acceptance evidence.

Contributors must have rights to the code they submit; changes are licensed
under the project's MIT license. Network-enabled and native-agent adapters
need independent sandbox, budget and permission review before promotion.
