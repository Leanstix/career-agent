# Contributing to Career Agent

We welcome bug fixes, tests, documentation and features aligned with the [roadmap](docs/ROADMAP.md).

1. Open an issue for substantial changes and describe the proposed behavior.
2. Fork the repository and create a focused feature branch.
3. Set up a local development environment using the README. Use synthetic candidate data only.
4. Add regression tests for changes to application behavior, and run `make test`.
5. For frontend changes, run `npm install` and `npm run build` inside `web/`.
6. Open a pull request explaining the problem, solution, test results and any security or privacy implications.

Keep commits focused, avoid unrelated changes, and never commit secrets, real resumes, personal information or credentials. Do not implement unauthorised provider scraping or submission. Report security issues privately as described in SECURITY.md.

By submitting a contribution you agree that it is licensed under the project's MIT License. Be respectful and constructive in all discussions.
