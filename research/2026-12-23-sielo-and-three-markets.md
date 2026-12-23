# Sielo's Arlo against our arm, and Europe, Australia and South Africa

23 December 2026. Desk research. Nobody has been contacted. The newest market numbers for Australia and South Africa are in section 9 of [the full report](2026-12-23-market-and-competitor-report.md).

## Sielo Robotics in short

- Ottawa company, [founded in 2024](https://www.marsdd.com/our-story/third-cohort-mobility-unlimited-hub/) from a University of Ottawa design course. [Co-founders](https://innovationfactory.ca/clients/sielo-robotics/): Evan Zeglinski-Spinney (CEO), Lucy Amos (COO), Laila Burns, Rafaël Hébert (CTO).
- For power wheelchair users with limited arm movement. The website says it works in the chair and in bed, folds behind the chair and adds no width ([website](https://www.sielorobotics.com/home)).
- Control: joystick, 3D mouse and voice. Sip-and-puff and eye tracking are in development.
- Raised [CA$1 million in May 2026](https://ca.news.yahoo.com/ottawa-company-develops-robotic-arm-080000010.html), not from venture capital. Building AI that records and repeats routine tasks. Home beta was planned by the end of 2026.
- Traction: [letters of intent for 22 units](https://obj.ca/seven-startups-health-tech-robotics-bootstrap-awards/), a pilot order of [up to 12](https://www.uottawa.ca/campus-life/news-all/student-startups-uottawa-assistive-robotics-co-designed-people-limited-mobility) and over 170 interviews.
- Price: not on its website. MaRS says existing arms cost about $120,000 and Arlo is "five times cheaper", so about $24,000 (currency not stated). Sielo elsewhere said ["a third" of competing products](https://interfaice.substack.com/p/designing-independence-an-interview).

## Design, side by side

Arlo's layout is read from the computer images on its website, so the real arm may differ.

| | Arlo | Ours (design, not built) |
|---|---|---|
| Layout | Post behind the chair; the arm appears to slide up and down it; two tubes swing sideways | Upright arm with shoulder and elbow that lift |
| Reach | "Floor to counter", no figure | About 56 cm from the shoulder |
| Lift | Not published | 1 kg |
| Weight | Not published | About 5.6 kg on the chair, plus 0.9 kg chair plate and 0.8 kg controller box |
| Joints | Not published | 5 plus gripper |
| Gripper | Two fingers in the images | Two; three-finger version being designed |
| Mounting | Behind the chair; also a bed | Table clamp or side of the chair |
| Looks | Black square tubes, motors showing at the joints | Printed shells, belts showing |
| Control | Voice, joystick, 3D mouse | Voice; carer teaches by showing |
| Cameras | On the post and above the gripper | Above the gripper |
| Price | About $24,000 (from the MaRS claim) | Target up to EUR 5,000 |

Why the layout matters: when the shoulder and elbow swing sideways, their motors don't hold the arm's weight. Only the lift does.

Proposed improvements, most useful to a user first (nothing changed in the CAD):
1. Fold away behind the chair.
2. Reach the floor and the mouth from a wheelchair. A sliding lift would do this; Ricardo decided on 23 Dec to leave it out of the first prototype and make it a next step.
3. Hold still if the power fails.
4. Joystick or 3D mouse as a backup.
5. Quick move from chair to table to bed.
6. Second camera up high.
7. Slim tubes, covered motors.

Keep: price, table version, teaching by showing, languages, limited grip force. Borrow ideas, not their design. Check their patents before building a similar lift: Innovation Factory lists "Intellectual Property" under Sielo's status.

## Three markets

| | Europe (NL, PT first) | Australia | South Africa |
|---|---|---|---|
| Who pays | Insurer or state; care homes from own budget | NDIS, the national disability scheme | Mostly families, some medical schemes |
| Approval | CE mark, likely class I | Local sponsor and TGA listing, likely class I | Lowest class was exempt from a licence in the guide I found |
| Possible wheelchair users (ceiling) | 12,000 to 98,000 in the EU | 750 to 6,100 | 1,700 to 13,900; 250 to 2,000 in medical schemes |
| Care homes | NL 127,000 people, PT over 105,000 beds | About 196,000 people | About 1,150 homes |
| Jaco sold there | Yes | Yes | None found |

User ceilings scale the two French estimates (1,850 and 15,000 people) by population. They are my own rough figures, and the high end is probably too high.

### Australia
- [About 196,000 people](https://www.gen-agedcaredata.gov.au/getmedia/7074af35-42f7-4029-b661-cd9c43e52b19/People-using-aged-care-fact-sheet-2025.pdf?ext=.pdf) lived in permanent aged care in June 2025. Population [27.99 million](https://www.abs.gov.au/media-centre/media-releases/australias-population-14-279-million-june).
- NDIS treats equipment from [AU$1,500 to AU$15,000 as mid-cost](https://ndis.gov.au/participants/assistive-technology/types-assistive-technology/what-mid-cost-or-high-cost-assistive-technology): an adviser recommends it. Above that it needs a full assessment and maybe a trial. EUR 5,000 is about AU$8,300 ([1.65 on 17 Dec](https://www.ofx.com/en-us/exchange-rates/eur-to-aud/)), so it would fall under the simpler rule.
- Jaco is sold by [Active Mobility](https://www.activemobility.com.au/patient-care/upper-limb-supports/jaco-robotic-arm). The page's instalment offer adds up to about AU$73,490.
- NDIS has paid for a powered arm brace, [MyoPro, in 2023](https://www.businesswire.com/news/home/20230206005559/en). I found no confirmed case of it paying for a robot arm.
- A [local sponsor lists the product](https://www.tga.gov.au/products/medical-devices/application-and-market-authorisation/supply-medical-device/steps-supply-device-sponsors) with the regulator (TGA). For the simplest class, the maker's own declaration goes with the application.

### South Africa
- Population [63.5 million](https://www.timeslive.co.za/news/south-africa/2026-07-31-one-in-four-live-in-gauteng-sa-population-hits-6352-million/), with [9.2 million](https://www.moonstone.co.za/members-paid-r25-4bn-directly-for-healthcare-in-2025-as-out-of-pocket-costs-climb/) in private medical schemes.
- Discovery, one large scheme, caps outside medical items at [R64,200 per family a year](https://www.discovery.co.za/wcm/discoverycoza/assets/medical-aid/benefit-information/2026/external-medical-items-benefit.pdf) on its top plans. That is roughly EUR 3,000 (my conversion), below our price. The document doesn't mention robot arms.
- Public patients report [waiting even for wheelchairs](https://pmc.ncbi.nlm.nih.gov/articles/PMC13443544/).
- About [1,150 care homes for older people, 415 officially registered](https://stride-dementia.org/?p=2439), mostly run by charities.
- A regulator guide says companies dealing only in the lowest class (A) are [exempt from a licence "until further notice"](https://www.sahpra.org.za/wp-content/uploads/2023/03/SAHPGL-MD-06_v3-Guideline-for-A-License-to-Manufacture-Import-Export-or-Distribute-Medical-Devices-and-IVDs.pdf). The guide is from 2023, and our class there isn't confirmed. Ask the regulator (SAHPRA).

### Does Sielo sell there?
I found no sign of Sielo selling or planning to sell in any of the three. An article on New Zealand says it has [no distributor or funder there](https://www.eweek.com/news/ai-robotic-arm-new-zealand-apac/).

## Order I'd go in
1. **Europe.** Largest group, one CE mark for the whole EU, contacts already started.
2. **Australia.** Someone pays, Jaco is expensive there, and our price fits the simpler rule. Needs a local sponsor and repair partner.
3. **South Africa for sales, but maybe early for a trial.** Ricardo's nationality and contacts can help, and I found no robot arm sold there. Few people have cover for it, so price matters most.

## Not checked
How care homes in Australia or South Africa buy equipment, import duty and VAT, repair costs at that distance, and the exact device class outside the EU.
