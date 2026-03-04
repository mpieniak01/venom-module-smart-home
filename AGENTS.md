# Coding Agent Rules (venom-module-google-home)

## Required gates
Before marking work as done, run:
1. `make pr-fast`
2. `make check-new-code-coverage`

## Scope boundaries
1. Keep business logic inside this module repo.
2. Do not add module-specific logic into Venom core.
3. Integrate with Venom core only via manifest + feature flags.
