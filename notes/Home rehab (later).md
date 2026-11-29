---
tags: [product, later]
status: later
source: https://claude.ai/artifact/Txrhnkw3PrvCn2W1gS6Xqp
---
# Home rehab (later)

Up: [[Robotonic]] · Same arm platform as [[Assistive arm]]
Full page: [Home rehab robot deep dive](https://claude.ai/artifact/Txrhnkw3PrvCn2W1gS6Xqp)

## Idea
A table-top robot guides a patient's arm through exercises at home. "Assist as needed" AI helps less as they improve and resists when stronger. The physio teaches exercises (freedrive) and follows progress on a dashboard.

## Why later
- Likely MDR class IIa (notified body) and high risk under the EU AI Act ([Johner](https://blog.johner-institute.com/regulatory-affairs/robotics-in-medical-technology-what-manufacturers-need-to-know/)).
- Needs a clinic partner, a co-founder and some revenue first.
- Decision 2026-11-29: assistive arm first, rehab later, on one back-drivable arm.

## Key facts
- Rehab robots USD 403M in 2025, upper limb USD 200M, ~15% a year ([GMI](https://www.gminsights.com/industry-analysis/rehabilitation-robots-market)).
- Sword Health (PT) got a national SNS contract for AI home physio, June 2026 ([gov.pt](https://portugal.gov.pt/pt/gc25/comunicacao/noticias/inteligencia-artificial-no-sns-reduz-tempos-de-espera-e-alarga-acesso-a-fisioterapia)).
- Best device shape found: flat five-bar handle robot (like H-Man). We chose instead to share the arm with the assistive product.

## Design rules that carry into the arm redesign
- Back-drivable (low-gear brushless motors, not SO-101 servos).
- Force sensing (handle sensor or motor current).
- Force and speed limits in the driver, big stop button, no pinch points.

## Physio dashboard needs
Adherence, range of motion, smoothness, how much the robot helped, pain and fatigue alerts, a one-page insurer report. GDPR and NEN 7510.

Related: [[Market research]], [[Decisions]]
