"""Root pytest configuration: registers the shared `testsupport` fixtures."""

pytest_plugins = [
    "testsupport.repositories",
    "testsupport.database",
    "testsupport.metrics",
    "testsupport.traces",
]
