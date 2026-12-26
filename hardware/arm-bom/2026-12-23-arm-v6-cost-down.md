# Arm v6: cost and where it can come down (23 Dec 2026)

Suggestions only. The design is unchanged and nothing is ordered; Ricardo still has to validate the design.
Full doc: https://claude.ai/artifact/8pBU3Cu8B5ZsRCTB2KctMW . Earlier pricing: 2026-12-22-arm-v3-cost.md.

## v6 cost
- Parts per arm ~EUR 1,575 incl. VAT (~EUR 1,300 ex VAT). Prototype cash ~EUR 1,660 (~EUR 1,190 without Jetson).
- Added since v4 (~EUR 110): ReSpeaker XVF3800 (~56), 40 mm speaker (8.54), mute button (~5), USB-C panel lead (~10), 12-pin cable to the controller box (est. 25), gripper pins. Gripper still 1 STS3215. Wheelchair mount optional (~30 est.).
- Price is now up to EUR 5,000 (decision 2026-12-23). At 3-4x full cost (https://predictabledesigns.com/how-to-price-your-new-electronic-hardware-product/) that allows ~EUR 1,250-1,650 per arm, which also has to cover assembly, packaging and service. v6 is at the edge.

## Options ranked by saving (EUR per arm, incl. VAT)
| # | Change | Saves | Trade-off | Suggestion |
|---|---|---|---|---|
| 1 | AI on laptop/tablet/cloud instead of onboard Jetson | 440-470 | More lag, needs Wi-Fi or a second device; voice stop word needs a local detector; hardware stop unchanged. Cheaper boards no help: Pi 5 8 GB USD 175, RK3588 sold out (https://www.cnx-software.com/2026/04/28/what-a-difference-two-years-make-comparing-sbc-prices-in-2024-and-2026/) | Prototype yes; product after tests |
| 2 | Buy via registered company, reclaim VAT | ~275 | None | Once registered |
| 3 | Servos from Feetech AliExpress stores (STS3250 USD 48-55, https://www.aliexpress.com/s/wiki-ssr/article/feetech-sts3250-price_1005006523697779) | ~150 | Fakes/old stock risk, 2-4 wk shipping | Yes, test each; ask for a 50-piece quote |
| 4 | Generic OV9732 camera module | ~30 | Recalibrate | Yes |
| 5 | ReSpeaker Lite 2-mic (GBP 23.40, https://thepihut.com/products/respeaker-lite-voice-assistant-kit-no-xiao) | ~29 | Weaker hearing of "stop" (safety) | Only if stop-word tests pass |
| 6 | eSun PETG-CF (USD 25.83/kg, https://3djake.com/esun/epetg-cf-black) | ~20 | Maybe a little weaker; stress tests left a factor of 2.2+ | After one test print |
| 7 | STS3215 on shoulder | 35-66 | Arm could drop if a spring fails | Not before bench tests |
| 8 | Cheaper 24 V brick | 60-70 | Medical (IEC 60601) supply likely needed, costs more | No |
| 9 | Drop VL53L5CX | 27 | Loses close-range check and slow zone | No |
| 10 | One custom PCB (ESP32, relay, fuses, bus) | 20-30 | Needs a board design and 50+ units | Later |

Ranks 1+3+4+6 save ~EUR 670: ~EUR 905 incl. VAT, ~EUR 750 with VAT back.
