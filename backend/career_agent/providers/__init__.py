from dataclasses import dataclass

@dataclass(frozen=True)
class Provider:
    name: str
    discovery_enabled: bool = False
    submission_enabled: bool = False
    reason: str = 'Authorised integration not configured'

    def search(self, query: str):
        raise NotImplementedError(self.reason)

    def submit(self, application):
        raise NotImplementedError(self.reason)

PROVIDERS = {name: Provider(name) for name in ('jobberman', 'glassdoor')}
