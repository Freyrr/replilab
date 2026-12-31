# Contributing to Replilab

**English** · [Italiano](CONTRIBUTING.it.md)

Thanks for helping. Issues and pull requests are welcome in English or Italian.
The interface is in English and Italian: new texts need both. So does the documentation:
the main version is in English, the Italian one is in `docs/it/` and in the `.it.md`
files. Code comments are in Italian.

## Report a problem

Open an [issue](https://github.com/Freyrr/replilab/issues) with what you did, what
you expected, what happened and your Replilab version. Never include passwords,
tokens, personal data or captures of sites you are not allowed to share.

## Propose a change

1. For anything bigger than a small fix, open an issue first so we can agree on it.
2. Read the [roadmap](docs/ROADMAP.md), the [decisions](docs/ADR/) and
   [AGENTS.md](AGENTS.md), which holds the development rules (in Italian). Where the decisions and
   the specification differ, the decisions win.
3. Fork the repository, create a branch and keep the pull request to one topic.
4. Add tests for every new behaviour. Tests must not use public sites.
5. Run the full check. It only needs Docker and Python, and it rebuilds and restarts
   your local Replilab stack:

   ```
   python scripts/check.py
   ```

6. In the pull request, say what changed, the result of the check and what you did
   not verify. GitHub runs the same check, and it must pass before merging.

## Rules that are not negotiable

- Only authorised applications may be analysed.
- Read-only by default: nothing that writes runs without a person's approval.
- No stealth, anti-bot evasion or CAPTCHA solving.
- Content from analysed sites is untrusted data, never instructions.
- No secrets in code, logs, prompts, tests or commits.
- Pinned dependency versions, and a reason for every new dependency.

AI-assisted contributions are fine if you have read, understood and tested them.

## License

Replilab is released under the [Apache License 2.0](LICENSE). Unless you state
otherwise, your contributions are submitted under the same license.
