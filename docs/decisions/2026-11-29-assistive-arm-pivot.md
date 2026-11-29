# 2026-11-29: Pivot to one arm platform: assistive arm first, home rehab later

## What
Robotonic moves from cobot teaching for integrators to a low-cost assistive robot arm for people who can't use their own arms (ALS, high spinal cord injury, SMA, MS). The arm has a camera and a language model inside: the user says "get me the cup", it finds the cup and does the task. A carer teaches new tasks by showing. Target price EUR 1,500-2,500. First task: drinking at a table. Ricardo will redesign the arm hardware later (mechanical design background); the SO-101 is the prototype.

Later (same day) Ricardo chose the platform path: design one back-drivable, force-sensing, gentle arm once. Sell it first as the assistive arm (likely MDR class I, self-certified). Add a home rehab mode later (physio teaches exercises, assist-as-needed, physio dashboard), likely class IIa with a notified body and high risk under the AI Act, so only with a clinic partner, a co-founder and some revenue. Rehab deep dive: https://claude.ai/artifact/Txrhnkw3PrvCn2W1gS6Xqp (rehab robots about USD 403M in 2025, upper limb USD 200M, https://www.gminsights.com/industry-analysis/rehabilitation-robots-market).

## Why
- Ricardo feels programming cobots in industry is already easy, so the old offer solves a small problem.
- Rejected on the way: learned cobot skills, demo data, policy testing, an operator training buddy (privacy: no filming workers), visual inspection (crowded, e.g. Siemens Inspekto).
- Assistive arms cost USD 20,000-35,000 (https://www.gminsights.com/industry-analysis/wheelchair-mounted-robotic-arm-market). About 150,000 Americans could benefit, only a few hundred arms are deployed (https://arxiv.org/pdf/2101.02750). NL insurance pays: about 150 arm devices a year, over EUR 2M (https://content.iospress.com/articles/technology-and-disability/tad210335).
- Nearly all existing work carries over: SO-101, freedrive teach mode, object detector, ACT/SmolVLA training, twin, LLM task file.
- Far from the ASML job, so lower IP risk (written side-activity permission still needed).

## What would change it
- Users and therapists say they would not use it, or not at this price.
- The arm can't do the drinking task reliably and safely near the face.
- No insurer or family willing to pay; or MDR effort too big for a part-time founder.
- Sielo Robotics (Ottawa, voice-controlled arm at "a third" of rival prices, https://interfaice.substack.com/p/designing-independence-an-interview) reaching EU users first at a similar price.

Market research page: https://claude.ai/artifact/GBK1atUGwehQX2MYC9AXoc
