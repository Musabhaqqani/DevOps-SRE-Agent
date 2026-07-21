import os

from github import Auth, Github, GithubIntegration


class GitHubClient:
    """PyGithub wrapper authenticated as a GitHub App scoped to
    `contents:write` + `pull_requests:write` only (research.md §5) — no
    permission to push to or manage protection on a protected branch, so
    FR-024 is enforced by the credential itself, not application logic. PR
    creation/review methods land in a later phase."""

    def __init__(self) -> None:
        app_id = os.environ["GITHUB_APP_ID"]
        private_key = os.environ["GITHUB_APP_PRIVATE_KEY"]
        auth = Auth.AppAuth(app_id, private_key)
        self._integration = GithubIntegration(auth=auth)

    def for_installation(self, installation_id: int) -> Github:
        return self._integration.get_github_for_installation(installation_id)
