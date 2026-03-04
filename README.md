# Venom Module: Google Home Bridge (Unofficial)

Optional module for best-effort command relay to Google Home via Gemini mobile bridge.

## Enable
1. Add module manifest to `API_OPTIONAL_MODULES`, for example:
   `manifest:/home/ubuntu/venom/modules/venom-module-google-home/module.json`
2. Enable backend flag:
   `FEATURE_GOOGLE_HOME_BRIDGE=true`
3. Enable frontend flag:
   `NEXT_PUBLIC_FEATURE_GOOGLE_HOME_BRIDGE=true`

## Key env
- `GOOGLE_HOME_BRIDGE_ENABLED=true`
- `GOOGLE_HOME_BRIDGE_MODE=mock` (`mock` or `unofficial_gemini_mobile`)
- `GOOGLE_HOME_BRIDGE_ALLOWED_USERS=user1,user2`
- `GOOGLE_HOME_BRIDGE_REQUIRE_CONFIRM_FOR_HIGH_RISK=true`
- `GOOGLE_HOME_BRIDGE_DATA_ROOT=/tmp/venom-google-home`

## API base path
- `/api/v1/google-home/*`

This module is unofficial and best-effort only.
