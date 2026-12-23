# Research and teaching kit offer (proposal, 2026-12-22)

Full version with tables: https://claude.ai/artifact/E7S3wxH6XSznKPvVqeKV2E

Status: prices AGREED 2026-12-23 (docs/decisions/2026-12-23-research-kit-prices.md): Starter EUR 1,490, arm kit EUR 4,900, teaching pack EUR 590. Nobody contacted.

## Offer
- Sell an "Assistive Robotics Lab Kit" to universities, OT (occupational therapy) schools and rehab research groups.
- Sold for research and education, not for patients, so no MDR approval. Every text says "not a medical device, not for use with patients".
- Two kits, one software stack:
  - Starter: SO-101 follower (built, calibrated), wrist + table camera, ESP32 safety box (stop button, ultrasonic slow zone, torque cap), MuJoCo twin, teach mode, find-by-name, voice with stop word, LeRobot/ACT, 6 lessons, 12 months support. EUR 1,490 ex VAT. Parts ~EUR 340, ~8 h work.
  - Research: Robotonic 0.5 m / 1 kg arm with Jetson. EUR 4,900 ex VAT (EUR 4,500 university floor), close to the assistive arm target of up to EUR 5,000. Parts ~EUR 1,200 (guess until arm costing lands), ~25 h work. Only after design check + 3 units x 50 h running.
  - Teaching pack only (lab owns SO-101s): EUR 590.
- Rough year 1 guess: 8 Starters + 2 Research + 5 packs = ~EUR 24.7k. No talks behind it.

## Rivals (list prices, checked 2026-12-22)
| Product | USD | Reach | Payload | Source |
| --- | --- | --- | --- | --- |
| SO-101 assembled pair (Seeed) | 269 | ~0.4 m | small | https://www.seeedstudio.com/SO-101-Assembled-Kit-Pro-p-6691.html |
| UFactory Lite 6 | 3,630 | 0.44 m | 0.6 kg | https://www.robotshop.com/products/ufactory-6-axis-robot-arm-lite-6 |
| Trossen WidowX AI | 4,546 | 0.70 m | 1.5 kg | https://store.trossenrobotics.com/products/widowx-ai |
| Kinova Gen3 lite | 14,424 | 0.76 m | 0.5 kg | https://www.robotshop.com/products/gen3-lite-6-dof-educational-professional-robot-arm-05kg-payload |
| Hello Robot Stretch 4 | 29,950 | mobile | small | https://www.hello-robot.com/purchase |

## First places to ask (planning only)
1. ISR Lisboa, IST (Feedbot meal-assist arm; moved from Kinova MICO to printed Niryo One-based arm to cut cost): https://isr.tecnico.ulisboa.pt/feedbot-a-symbiotic-robotic-arm-for-meal-assistance/
1. M-ITI / ITI Funchal (Feedbot partner; Ricardo in Madeira until 7 Jan). Same source.
1. Zuyd Research Centre for Assistive Technology in Health Care + Zuyd OT bachelor Heerlen (281 students): https://t-professional-hz-corporate.finalist.nl/en/research/centres/assistive-technology-in-health-care , https://www.studiekeuze123.nl/opleidingen/1409-opleiding-voor-ergotherapie-zuyd-hogeschool-hbo-bachelor
1. TU Dortmund IHRI (Jens Gerken; Kinova Jaco studies): https://ihri.reha.tu-dortmund.de/details/ihri-at-rehacare-in-duesseldorf-34043
2. CRPC Calouste Gulbenkian Lisbon (tested Feedbot); UT Biomechanical Engineering (A-Gear, NEUBOTICS); HAN and HvA OT; ESS Alcoitão OT.
3. TU/e + Fontys Eindhoven; INESC TEC / FEUP (not checked).

## Conditions before selling
- Written permission for the side activity first.
- KVK + VAT number.
- CE: EMC, radio rules (ESP32 Wi-Fi/BT), CE-marked mains adapter. Machinery Regulation 2023/1230 applies from 20 Jan 2027; software safety functions count as safety components; cyber safety required: https://www.pilz.com/en-SG/support/law-standards-norms/manufacturer-machine-operators/machinery-regulation
- Before Starter: voice + drink demo on the real SO-101, ESP32 safety box software, 6 lesson plans.
