# DPIA draft: Kimmy assistive arm (GDPR Art 35)

Draft 0.1, 2026-12-25. For Robotonic's cloud features and as a template for care homes. Not legal advice; a privacy lawyer reviews before the first trial.

## Why a DPIA is needed
Health data of vulnerable people, a camera and microphone in private rooms, new technology (AI). The EDPB lists these as high-risk signs; two or more means a DPIA.

## What is processed

| Data | Where | Kept | Who sees it |
|---|---|---|---|
| Camera frames | Jetson memory only | Not kept (overwritten every frame) | Nobody |
| Sound | Jetson memory, 2 s buffer | Not kept | Nobody |
| Recognised commands ("get my cup") | Jetson | Not kept after the move | Nobody |
| Safety event log (codes, times, values) | Jetson + ESP32 flash | Product life, for safety | Service technician with user's yes |
| Companion chat text (if turned on) | Jetson, sent to cloud model as text | Jetson 30 days; cloud none | User |
| Help requests to a carer (if turned on) | Cloud relay | 30 days | Named carers |
| Consent record | Jetson + cloud account | While the account exists | Robotonic |

## Risks and measures

| Risk to people | Likelihood before / after | Measures |
|---|---|---|
| Pictures of the user or visitors leak | High / Low | PR-01, PR-02, PR-04, PR-05, PR-09, no saving, no upload |
| Health details in chat leak or are reused | Medium / Low | Text only, EU region, no retention, DPA with AWS, PR-13, PR-16 |
| Staff feel watched | Medium / Low | No staff logging, PR-08, works-council note (PR-20) |
| User feels pushed or dependent | Medium / Low | PR-10, PR-11 |
| Person without capacity didn't agree | Medium / Low-Medium | Representative consent, Kimmy respects a spoken "no", Wzd check |
| Someone takes over the arm remotely | Low / Low | PR-17, no open ports, signed updates |
| Wrong person gets data export | Low / Low | Export only on the arm, with the user's yes |

## Residual risk
Acceptable for trials once PR-01 to PR-17 are built and tested, and the lawyer has checked consent and care home roles. Re-do this DPIA before any cloud picture feature.

## Sign-off
Robotonic: ______ Date: ______ Care home (if used): ______
