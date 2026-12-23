# Robotonic: market and competitors, updated with your comments

Version 2, 23 December 2026. This replaces the version emailed that morning. It is about a 20-minute read, and sections 1 to 3 give you the main points in five. My own estimates and opinions are marked. Some pages opened as copies saved in recent weeks, so confirm a price before you quote it.

## 1. The short version

- **There is a gap, but others have seen it.** Arms for wheelchairs cost about $20,000 to €55,000. Sielo and Yuna are building cheaper ones with AI. I found no list price or confirmed customer delivery for either.
- **Sielo is the rival to beat.** Its arm, Arlo, folds away behind the wheelchair. It has no Europe, Australia or South Africa sales that I could find.
- **Kimmy's place:** a low-cost arm that fetches a drink, talks in your language, and learns new tasks from a carer. I found nobody selling all of that in one product.
- **Time saved is the sales argument.** Our estimate is about 100 minutes of care per person per week in a care home, with a range of 20 to 230. Nothing has been measured yet.
- **Market order I'd choose:** Europe, then Australia, then South Africa. At €5,000 the arm could pay for itself in about two years in the Netherlands and Australia, on our estimate. In South Africa it wouldn't on wages alone.
- **The biggest unknown is still users.** We have done no interviews for the arm, and Kimmy has only worked in simulation.

## 2. Your comments, answered

### How would a carer teach Kimmy?
**By steering it through the task once, with the camera helping.** The carer moves the arm through the task with a joystick or a small copy of the arm, and gives it a name, such as "my tea mug". The camera then finds the mug each time, even if it has moved.

- **Pushing the arm by hand would be nicest,** but the motors in today's design are geared too stiffly for that. It would need a different motor later.
- **Learning only from watching a person** is harder, because a human hand and a gripper move differently. I'd leave that for later.
- **Status:** this is the plan. Carer teaching hasn't been tested on the new arm.

### Should the camera watch for choking and alert the nurses?
**Not in the first version.** Your instinct to leave it for later is right.

| For | Against |
|---|---|
| Care homes worry about choking and falls | A missed choking could cost a life, and people would rely on it |
| The camera is already there | False alarms wear staff out |
| It could make Kimmy worth a monthly fee | Filming people in their rooms needs consent and strict privacy rules |
| | It would probably move us from the simplest medical class (I) to [class IIa](https://claude.ai/artifact/9Aacy6dJtxfKSL1V9xJYbo), which needs an outside approval body, and could make it high-risk under the EU AI Act |

The best evidence I found is a warning. Two South Australian care homes tried AI cameras for 12 months. They got [more than 12,000 false alerts, and at least one real fall went unanswered](https://www.ifsecglobal.com/video-surveillance/ai-video-surveillance-care-home-trial-produced-too-many-false-alarms-say-auditors/). Even near the end, the system caught only 22% of real events.

**Start with this instead:** "Kimmy, call the nurse", plus a button. The person asks for help, so Kimmy doesn't have to judge what it sees. If we add camera alerts later, sell them as an extra and never as a guarantee.

### Is 90 cm of reach and 1 to 1.5 kg of lift over-engineering?
**1 kg is enough. A 90 cm arm is too much for a table, but a wheelchair user does need to reach further than we do now.**

- **Lift:** one design team, citing earlier studies, says [81% to 90% of the objects people handle daily weigh under 300 g](https://www.resna.org/sites/default/files/conference/2021/NewEmergingTechnology/73_Clou%C3%A2tre.html). A full one-litre carton is about 1 kg. So 1 kg already has room to spare.
- **Reach at a table:** our arm reaches 56 cm from the shoulder. In simulation that is enough to fetch a cup and bring it to the mouth, if the base stands close. Nobody has tried it for real.
- **Reach on a wheelchair:** owners use their arms for [drinking and opening doors most](https://doi.org/10.1080/09638288.2025.2466725), and they also pick up dropped things. That means getting to the floor, which 56 cm probably won't.
- **A longer arm is the expensive answer.** Holding 1 kg at 90 cm takes about 60% more turning force than at 56 cm, before counting the arm's own weight. Letting the base slide is the other way: a simulation study found it [made the floor easier to reach](https://iris.unibs.it/retrieve/ddc633e3-3a5d-4e2e-e053-3705fe0a4c80/PID4196895_2.pdf). Sielo's arm appears to slide too.

**Decided on 23 December:** the first prototype has no sliding lift. The lift is a next step, after the prototype works. Until then, expect that the arm can't reach the floor from a wheelchair, so test it on cups and other things at table height.

### Two fingers or three?
You chose three, in the style of the EXXOMOVE gripper. It is designed to fit the same mount, but not printed or tested yet. Whatever the shape, it needs a gentle grip: one person who tried a Jaco [nearly crushed a foam cup](https://smanewstoday.com/columns/sma-challenges-eased-jaco-robotic-arm/).

### What do iARM and Jaco users say?
- **They love** drinking, eating, opening doors and picking things up without asking. Several call it life-changing.
- **They dislike** slow control with constant mode switching, about 10 kg on the chair, months or years of waiting for funding, and repair costs.
- **What that means for us:** voice goes straight at the biggest complaint. A light arm, a loan arm during repairs and ready-made paperwork for the insurer would answer the rest.
- The sources and the five approved interview emails (one goes out on 4 January, four on 11 January) are in [PR 51](https://github.com/ricardoantoniocip-spec/cobot-teaching/pull/51).

## 3. The business case: care time saved

This is our own estimate, not a measurement. It is built on published care studies plus assumptions. The full sums are in [Care time the Kimmy arm could save](https://claude.ai/artifact/TYRsdNtYtg8JkvzTqc38uF).

| | Low | Middle | High |
|---|---|---|---|
| Care home, minutes saved per person per week | 18 | **102** | 230 |
| At home, minutes saved per person per week | 28 | **143** | 330 |

How long until a €5,000 arm has paid for itself in staff time, in the middle case. Repairs and power are not included.

| Country | Cost of a care hour used | In a care home | At home |
|---|---|---|---|
| Netherlands | €30 | 1.9 years | 1.3 years |
| Australia | €26 | 2.2 years | 1.6 years |
| Portugal | €9 | 6.3 years | 4.5 years |
| South Africa | €2 | 28 years | 20 years |

- **It counts only** people who can't lift a cup but can swallow safely. In studies, [54% to 59% of care home residents](https://doi.org/10.3390/jcm11092605) screen positive for swallowing problems, so many would not qualify.
- **Eating isn't counted,** because the arm can't feed anyone safely yet.
- **The honest catch:** many residents get very little help today, and time nobody spends can't be saved. For those homes the better line is "more drinks without more staff".
- **Safe to say in public:** "We estimate Kimmy could save carers around one and a half hours per person per week by letting people drink and fetch things on their own, and we will measure the real figure in our first trials."
- **For comparison,** Tessa's pilot reported [about 65 minutes per client per week](https://www.icthealth.nl/magazine/editie-01-2023/impact-tinybot-tessa-op-zelfredzaamheid), measured by the care staff themselves. Tessa only talks, so that figure can't be used for our arm.

## 4. Who Kimmy could help

### Care homes (test first)
- The Netherlands had [127,000 people in care institutions in 2024](https://nltimes.nl/2026/09/03/seniors-receiving-care-home-20-percent-nursing-homes-fewer-residents). Portugal has [more than 105,000 care home beds](https://www.dn.pt/sociedade/portugal-sem-vagas-para-idosos-70-dos-lares-com-lotao-esgotada-preos-mdios-superam-os-1900).
- In a Dutch survey from 2015/16, [nearly 35% of residents were always in a wheelchair and 40% had dementia](https://www.eerstekamer.nl/overig/20170922/ouderen_in_verpleeghuizen_en/document).
- Good one-to-one help at meals took [35 minutes per resident per meal, against 6 minutes in usual care](https://doi.org/10.1093/gerona/59.9.m966) (three US homes, 2004, via PubMed). So the need for help is real. It doesn't prove a robot can give it.
- **Risks:** dementia, choking, and staff having to stay close anyway.
- **Not found:** how many residents can ask for a drink but can't lift the cup, or any trial of a robot arm helping them drink.

### Wheelchair users who can't use their hands (design with them)
- This group has the clearest need: ALS, high spinal cord injury, muscle diseases.
- In a German ALS study, [10 of the 14 users who answered used their arm every day](https://neurolrespract.biomedcentral.com/articles/10.1186/s42466-024-00342-3). Of 85 patients surveyed, only 32 got an arm. It took 197 days on average, and 11 died before theirs came.
- How many people? France first estimated [at most 1,850](https://www.has-sante.fr/upload/docs/evamed/CNEDIMTS-7423_JACO_23%20avril%202024_7423_avis.pdf), then [at most 15,000](https://www.has-sante.fr/upload/docs/evamed/CNEDIMTS-7742_JACO_7742_11%20mars%202025_avis.pdf) a year later, using wider data. Scaled by population (my estimate), the ceiling is 490 to 3,900 people in the Netherlands, 290 to 2,300 in Portugal and 12,000 to 98,000 in the EU. The high end probably counts many who wouldn't qualify. Section 9 has Australia and South Africa.

### Stroke survivors (third)
- The EU had [9.53 million stroke survivors in 2017](https://pubmed.ncbi.nlm.nih.gov/32646325/). In the Netherlands, GPs know of [about 578,800 people](https://www.vzinfo.nl/beroerte/leeftijd-en-geslacht/naar-type) who had a stroke, including mini-strokes.
- Four years after rehab, [36 of 54 patients called loss of arm function a major problem](https://doi.org/10.1080/096382899297459) (1999, read via PubMed because the journal page didn't open for me).
- Many still have one good hand. They may need an object held still while they open or cut it. Our arm can't do that yet.
- **Not found:** how many have an arm they can't use and would want a robot.

### Older people at home who want help and company
- In the EU, [40% of women and 19% of men aged 65 and over live alone](https://ec.europa.eu/eurostat/web/products-eurostat-news/-/ddn-20200623-1) (2019 data). Across all adults, [13% feel lonely most of the time](https://joint-research-centre.ec.europa.eu/scientific-activities/survey-methods-and-analysis-centre/loneliness/loneliness-prevalence-eu_en) (2022).
- In a small US study of 21 older adults, people [preferred a robot for fetching, lifting and cleaning, and a human for personal care and leisure](https://pmc.ncbi.nlm.nih.gov/articles/PMC4138547).
- A review of 19 studies with 1,083 older adults found that [social robots reduced loneliness, and more so in institutions than at home](https://pmc.ncbi.nlm.nih.gov/articles/PMC12598933/). The authors warn the effect may be overstated.
- **My reading:** company makes people want to keep Kimmy. The arm is what makes it different.

## 5. Competitors: robot arms

### Arlo, by Sielo Robotics (Canada), our main competitor
- **Site:** [Sielo Robotics](https://www.sielorobotics.com/)
- **Company:** Ottawa, [founded in 2024](https://www.marsdd.com/our-story/third-cohort-mobility-unlimited-hub/). Raised [CA$1 million in May 2026](https://ca.news.yahoo.com/ottawa-company-develops-robotic-arm-080000010.html).
- **Price:** not published. MaRS, a Canadian start-up hub, calls it "five times cheaper" than $120,000 arms, so about $24,000.
- **Does:** works on a power wheelchair and in bed. Controlled by voice, joystick or 3D mouse.
- **Stage:** [22 letters of intent](https://obj.ca/seven-startups-health-tech-robotics-bootstrap-awards/) and a pilot order of [up to 12 arms](https://www.uottawa.ca/campus-life/news-all/student-startups-uottawa-assistive-robotics-co-designed-people-limited-mobility). Home tests were planned by the end of 2026.

**The designs side by side.** Arlo's layout is read from the pictures on its website, so the real arm may differ.

| | Arlo | Ours (design, not built) |
|---|---|---|
| Layout | Post behind the chair; the arm appears to slide up and down and swing sideways | Upright arm that lifts with its shoulder and elbow |
| Reach | "Floor to counter" | About 56 cm |
| Lift | Not published | 1 kg |
| Weight on the chair | Not published | About 5.6 kg, plus 0.9 kg for the chair plate and 0.8 kg for a controller box |
| Gripper | Two fingers | Changing to three |
| Teaching | AI that records and repeats routine tasks | Carer shows it a task |
| Price | About $24,000 | Up to €5,000 |

**What I'd improve in ours over time, most useful first:** fold away behind the chair, reach the floor and the mouth (the sliding lift, after the first prototype), hold still if the power fails, add a joystick as backup, move quickly between chair, table and bed, add a second camera up high, and cover the motors.

**What we already do better on paper:** price, a table version for care homes, and several languages. They are ahead with real users. Look at their patents before we build a similar lift.

### Jaco, by Kinova (Canada)
- **Site:** [Jaco product page](https://assistive.kinovarobotics.com/product/jaco-robotic-arm)
- **Price:** not published. One guide says [about $35,000](https://www.thebotscout.com/service-robots/feeding-robot-arms/). ORTHOPUS says the most popular arm, which it doesn't name, costs [nearly €55,000](https://orthopus.com/focus-on-assistive-robotic-arms/).
- **Does:** mounts on a power wheelchair, reaches 90 cm, lifts 1.3 kg at full reach. Works with the chair's joystick, a head array or sip-and-puff.
- **Doesn't:** the product page mentions no voice, camera or AI.
- **Owners' complaints:** in [a study of 11 owners](https://pmc.ncbi.nlm.nih.gov/articles/PMC12353078/), 9 disliked switching between chair and arm, and 8 reported fragile fingers or weak grip.
- **How we differ:** you ask for the cup instead of steering to it, at a much lower target price. Kinova is ahead on everything proven: years of use, approval and service.
- **Watch:** Kinova is the arm partner in a [US project of up to $41 million over five years](https://assistive.kinovarobotics.com/uploads/Kinova-Joins-ARPA-H-Project-to-Advance-Assistive-Mobility-and-Independence.pdf) to build a smarter arm.

### iARM, by Assistive Innovations (Netherlands)
- **Site:** [Assistive Innovations](https://www.assistive-innovations.com/informatie-over-vergoedingen) (Dutch). Made in Didam.
- **Price:** not published. Dutch basic health insurance usually pays.
- **Does:** [reaches 90 cm, lifts 1.5 kg and weighs 9 kg](https://www.afm-telethon.fr/sites/default/files/media/documents/%5BPATI_FT%5D_MBSUP_FT_BR02_iARM_2017.09.pdf) (2017 sheet). It clips onto a power wheelchair, with joystick or app control.
- **Doesn't:** no voice or AI on the pages I read, and it only fits some wheelchair electronics.
- **How we differ:** voice, camera, learning from a carer, and price. Their big advantage is contracts with all Dutch health insurers.
- **Users:** I found no published study of iARM users alone, so interviews would teach us something new.

### BATEO, by ACCREA (Poland), sold by EXXOMOVE (Germany)
- **Sites:** [EXXOMOVE arm page](https://www.exxomove.de/index.php/armmobilitaet) (German), [ACCREA](https://www.accrea.com/)
- **Price:** not published.
- **Does:** reaches 1 m and lifts 1.5 kg, says the seller. The [maker's own page](https://www.accrea.com/products/bateo/) says 90 cm and 1 kg. Works through the wheelchair controls, special glasses, or [a phone app with tiny finger movements](https://www.ot-world.com/en/programme/exhibitor-highlights/greater-independence-in-daily-life-exxomove-introduces-new-features-for-bateo-and-carbonhand).
- **Doesn't:** no voice or AI task skills mentioned.
- **How we differ:** it is steered by the user. Kimmy should do the whole task from one request.

### Yuna, by Yuna Robotics, new and very close to our idea
- **Site:** [Yuna Robotics](https://yunarobotics.com/)
- **Price:** not published. The site promises an "accessible tier".
- **Says it does:** you ask out loud, such as "hand me my water", and the AI plans and does it. Two depth cameras, joystick mode, wheelchair users.
- **Stage:** waitlist and early access. I couldn't find who founded it, where it is, or any independent test.
- **How we differ:** same core idea, so voice plus AI alone won't make us special. Our angles are care homes, European languages, company, and carers teaching it.

### VoiceGuard (research, not a product)
- **Paper:** [VoiceGuard on arXiv](https://arxiv.org/pdf/2611.19984)
- It uses the same SO-101 arm as yours. It delivered 16 of 20 items and stopped 20 of 20 times, in about 0.2 seconds. Only lab members tested it.
- **Why it matters:** it shows the approach works, and that 80% success isn't good enough for a product.

### Related aids that aren't robot arms
- [Carbonhand](https://www.bioservo.com/), by Bioservo (Sweden): a glove that strengthens grip, including after a stroke. [About $7,000](https://www.notebookcheck.net/Bioservo-opens-sales-of-Carbonhand-assistive-grip-strengthening-robotic-glove-to-everyone-in-the-US.872673.0.html). It needs some hand movement. This is the main rival for stroke survivors.
- [Supporter](https://livingmadeeasy.org.uk/product/orthopus-supporter-powered-arm-support), by ORTHOPUS (France): a powered support that lifts your own arm. Price on request.

## 6. Competitors: eating robots

### Obi (United States)
- **Site:** [Obi](https://meetobi.com/)
- **Price:** [$11,494](https://www.schoolhealth.com/obi-feeding-device) to [$12,950](https://especialneeds.com/products/obi-robotic-self-feeder) in US shops, [€10,667 before tax](https://accesshub.at/en/produkte/obi-feeding-robot/) in Austria, where it is also aimed at care homes.
- **Does:** brings food from four bowls to the mouth when the user presses a switch. Sold in over 20 countries.
- **Doesn't:** its site describes feeding only, not fetching objects or conversation.
- **How we differ:** Kimmy should fetch different things and talk, at about half the price. Obi is finished, on sale and proven at one job.

### Bestic, by Camanio (Sweden)
- **Listing:** [EASTIN product database](https://www.eastin.eu/en/searches/products/detail/database-siva/id-20803). I couldn't open the maker's own site, so check that it is still sold.
- **Price:** one guide says [above €6,500](https://www.thebotscout.com/service-robots/feeding-robot-arms/).
- **Does:** a spoon-feeding arm. **How we differ:** the same as with Obi.

## 7. Competitors: companions that talk

### Ato, by Eighteen Labs (San Francisco)
- **Site:** [Ato](https://heyato.ai/)
- **Price:** $179. Optional membership is $20.75 a month.
- **Does:** a radio-style box that chats, checks in, gives reminders and passes on family messages. More than 50 languages, including Portuguese. The next batch ships from February 2027.
- **Doesn't:** no arm, no fall detection, not an emergency service.
- **Traction:** the company says [over 1,300 shipped, average user age 82](https://www.prweb.com/releases/ato-is-the-voice-first-ai-companion-to-combat-senior-loneliness-and-empower-family-caregivers-302756517.html) (April 2026).
- **How we differ:** Kimmy can hand you things. As a pure talker, Ato is cheaper than we could be.

### ElliQ, by Intuition Robotics
- **Site:** [ElliQ plans and prices](https://elliq.com/products/monthly-subscription)
- **Price:** $249.99 to join, then $49.99 a month on a yearly plan or $59.99 monthly.
- **Does:** starts conversations, gives health reminders, connects family. [English only and US only](https://bestrobotscompared.com/care-robots/elliq-review/), according to a December 2026 review.
- **Evidence:** New York State reports [834 people had joined, and 94% of clients feel less lonely](https://aging.ny.gov/system/files/documents/2026/02/nysofa-elliq-project-update-2026.pdf). That comes from the programme's own users, not a controlled trial.
- **How we differ:** an arm, Europe, and more languages.

### Navel, by Navel Robotics (Germany), the companion to study for care homes
- **Site:** [Navel Robotics](https://www.navelrobotics.com/)
- **Price:** [€28,000 to buy or €970 a month](https://worldcrunch.com/tech-science/artificial-empathy-at-a-german-nursing-home-a-social-robot-is-learning-to-care/), according to a newspaper report.
- **Does:** talks, tells stories and sings with residents. The site says over 70 languages. The company says [100 are in daily use in care homes](https://heise.de/-11194230).
- **Doesn't:** no fetching described. Staff often carry it around, and one manager called it "a very expensive entertainment device".
- **How we differ:** Kimmy does a useful job as well as talking, at under a fifth of the price. Navel already has the customers.

### Abi, by Andromeda Robotics (Australia)
- **Profile:** [Abi](https://agedcarerobot.com.au/profile-abi) on an Australian care robot site
- **Price:** not published. One home reported leasing it for about AU$1,200 a month in 2024.
- **Does:** company for care home residents. The maker claims 90 languages. One group, mecwacare, put one in each of its 22 homes in April 2026.
- **Why it matters:** Australian care homes already pay for robots. A care provider in Western Australia got [AU$982,000 in lottery funding](https://insideageing.com.au/brightwater-secures-nearly-1-million-for-was-first-purpose-built-young-onset-dementia-home-and-companion-robot-trial/) for a project that includes an Abi trial.

### Tessa, by Tessa.Care, formerly Tinybots (Netherlands)
- **Site:** [Tessa.Care](https://www.tessa.care/)
- **What it is:** a small talking robot shaped like a flower pot, with no arms or wheels. At set times it says things like "time to drink something" or "your visitor is coming", and the person can answer yes or no. Carers and family set it up in an app. It is for people with dementia or a brain injury.
- **Price:** [€84 a month before VAT](https://www.zn.nl/app/uploads/2024/04/Publicatie-Dagstructuurondersteuning-4-4-2024.pdf), rented by care organisations, plus €126 for logistics.
- **Founders:** Wang Long Li started it in 2015 and still runs it. Co-founder Robert Paauwe [left in 2019](http://www.robertpaauwe.com/about/).
- **The insurers:** none has a contract with Tessa. They tested it, called it good practice, and care organisations bill it under home-care codes that already exist.
- **What to copy:** sell to the care home, rent as well as sell, let staff measure the minutes saved, and pass the insurers' tool test early.
- **How we differ:** Tessa reminds you to drink. Kimmy should hand you the drink. The email to Wang Long Li is approved for 11 January, in [PR 52](https://github.com/ricardoantoniocip-spec/cobot-teaching/pull/52).

## 8. Big home robots

- [Stretch 4](https://hello-robot.com/purchase/), by Hello Robot (US): a wheeled robot with an arm, $29,950. Certified only for labs and research today.
- [NEO](https://www.1x.tech/), by 1X: a humanoid at [$20,000 or $499 a month](https://blog.robozaps.com/b/1x-neo-review). US orders only, other countries planned for 2027, and no customer delivery confirmed by late November.
- Sprout, by Fauna, which Amazon owns: [$50,000 today, and mass-market use is years away](https://finance.yahoo.com/technology/ai/articles/amazon-robot-built-household-chores-141509839.html), says the company.
- Home AI is still unreliable: Figure reported [56% full-task success in 30 unfamiliar homes](https://www.humanoidsdaily.com/features/humanoid-robotics-physical-ai-2026-year-in-review).

**My reading:** these are too expensive and too general to stop you now. Their prices could fall in three to five years, so a simple arm that does a few jobs very well needs to be on the market before then.

## 9. The three markets: Europe, Australia, South Africa

| | Europe (NL and PT first) | Australia | South Africa |
|---|---|---|---|
| Who pays | Insurer or state; care homes from their own budget | NDIS, the disability scheme, under 65; aged-care scheme over 65 | Mostly families; some medical schemes; the Road Accident Fund |
| Possible wheelchair users, ceiling (my estimate) | 12,000 to 98,000 in the EU | 750 to 6,100 | 1,700 to 13,900, of whom 250 to 2,000 have a medical scheme |
| Care homes | NL 127,000 people, PT over 105,000 beds | About 196,000 people | About 1,150 homes |
| Jaco on sale | Yes | Yes, about AU$73,490 | None found |
| Pays back in staff time? | NL about 2 years, PT 4.5 to 6 | About 2 years | No |

The ceilings scale two French estimates by population. The high end is probably too high.

### Australia: the best second market
**How many people**
- [About 196,000 people](https://www.gen-agedcaredata.gov.au/getmedia/7074af35-42f7-4029-b661-cd9c43e52b19/People-using-aged-care-fact-sheet-2025.pdf?ext=.pdf) lived in permanent aged care in June 2025. [42% were in the "not mobile" groups](https://www.gen-agedcaredata.gov.au/getmedia/a7a058d4-6d91-410a-96d7-47bb1cec1316/People-s-care-needs-in-aged-care-fact-sheet-2025.pdf?ext=.pdf), about 82,000 people. Not all of them have weak arms.
- NDIS, for people who joined before 65, had [6,644 members with spinal cord injury, 11,192 with stroke, 12,531 with MS and 19,041 with cerebral palsy](https://www.ndis.gov.au/media/8793/download?attachment=) in June 2026. Only some can't use their hands.
- About [440,000 stroke survivors](https://strokefoundation.org.au/what-we-do/research/economic-impact-of-stroke-in-australia) live in the community.

**Who pays**
- **Under 65, NDIS:** equipment from [AU$1,500 to AU$15,000](https://ndis.gov.au/participants/assistive-technology/how-buy-or-rent-assistive-technology/how-buy-mid-cost-or-high-cost-assistive-technology) needs written evidence from a therapist or adviser. Above that it needs a full assessment and a quote. €5,000 is [about AU$8,300](https://www.ofx.com/en-us/exchange-rates/eur-to-aud/), so we'd fall under the simpler rule. Jaco wouldn't.
- **Over 65, at home:** [Support at Home](https://www.health.gov.au/our-work/support-at-home/delivering-services-for-support-at-home/assistive-technology-and-home-modifications-at-hm-scheme) funds equipment up to AU$15,000, and more with a quote. A therapist has to prescribe the high level.
- **Care homes:** I expect they'd pay from their own budget, but I couldn't confirm it.
- **Not found:** a confirmed case of NDIS paying for a robot arm.

**How to get in**
- A local company, called a sponsor, has to list the arm with the regulator. A dealer can do that. [Active Mobility](https://www.activemobility.com.au/patient-care/upper-limb-supports/jaco-robotic-arm) sells Jaco, and [NovitaTech](https://www.novitatech.com.au/shop/robotic-feeding-device/) in Adelaide sells the Obi eating robot for AU$15,569.
- **First pilot I'd aim for:** one care home and two or three arms, through one of those dealers. [ARIIA](https://www.ariia.org.au/programs/aged-care-partnering-program) matches tech firms with care homes, but has no openings right now.

### South Africa: a trial first, sales later
- **Few people have cover.** About [9.2 million](https://www.moonstone.co.za/members-paid-r25-4bn-directly-for-healthcare-in-2025-as-out-of-pocket-costs-climb/) of [63.5 million people](https://www.timeslive.co.za/news/south-africa/2026-07-31-one-in-four-live-in-gauteng-sa-population-hits-6352-million/) are in medical schemes. Discovery caps outside medical items at [R64,200 per family a year](https://www.discovery.co.za/wcm/discoverycoza/assets/medical-aid/benefit-information/2026/external-medical-items-benefit.pdf) on its top plans, roughly €3,000.
- **One payer worth asking:** the Road Accident Fund covers future costs for people injured on the road, [including assistive devices](https://www.arrivealive.mobi/post-accident-medical-claims-and-the-raf). I found no case of it paying for a robot arm.
- **Public patients** report [waiting even for wheelchairs](https://pmc.ncbi.nlm.nih.gov/articles/PMC13443544/).
- **Care work is paid too little** for time savings to sell the arm. Independence has to be the argument.
- **Not found:** a reliable count of stroke survivors, or of people who can't use their arms.
- **My view:** your contacts and nationality make it a good place for an early trial with a private rehab clinic.

### Order I'd go in
1. **Europe:** the largest group, one CE mark for all of the EU, and contacts already started.
2. **Australia:** someone pays, wages are high, and our price fits the simpler rule. It needs a dealer who can also repair.
3. **South Africa:** a trial through your contacts, then sales once the price is lower.

## 10. Where Robotonic stands

### What could set us apart
- A target price of up to €5,000.
- One request does the whole task, with no steering. Steering is what arm owners complain about most.
- A carer teaches a new task by showing it.
- Help and company in one product. Tessa reminds you to drink; Kimmy should hand you the drink.
- A fixed table arm that a care home can share between residents.

### What won't set us apart on its own
- **Voice and AI:** Sielo and Yuna have the same plan.
- **Repeating taught tasks:** Sielo is building AI that records and repeats routines, so ours has to be easier for a carer to use.
- **Many languages:** Ato says 50+, Navel says 70+. We need languages, but they aren't a selling point alone.
- **Chat alone:** Ato does it for $179.

### What we don't have yet
- A tested product. Kimmy fetches a cup and answers in English, Dutch and Portuguese in simulation only. Carer teaching is not tested on the new arm.
- Interviews, users, medical device approval or insurer contracts.

## 11. Languages and company: what I'd build

- **Start with English, Dutch and Portuguese.** They match your first countries, and Kimmy already has them in simulation. German would be next, for the biggest nearby market.
- **There is a real care reason for languages.** Dementia can make people [lose their second language and fall back on their mother tongue](https://www.rug.nl/about-ug/latest-news/news/archief2026/nieuwsberichten/dementia-in-migrants-does-care-in-the-native-language-help). The University of Groningen says people with a migration background are the fastest-growing group with dementia. So Turkish or Arabic could matter in Dutch care homes.
- **Company:** Kimmy starts a chat, remembers what you like, and passes on family messages. Arm commands and the stop word should keep working without internet or a subscription.
- **Subscription (my proposal):** €15 to €30 a month for longer chats and a family app. That sits around Ato's price and well below ElliQ's.
- **Limits:** no health claims, and always say it is an AI. Kimmy should add to human contact, not replace it.

## 12. Who pays

- **Netherlands, at home:** basic insurance can cover a robot arm. An arm given on loan by a contracted supplier [costs the user nothing](https://www.zilverenkruis.nl/-/media/zilverenkruis/files/consumenten/vergoedingen_downloads/2026/reglementen/94492-2602-reglementhulpmiddelenbasisstart.pdf) at Zilveren Kruis; the yearly deductible applies only to consumables and running costs. [Interpolis's page](https://www.interpolis.nl/service/zorg/vergoedingen/armondersteuning-eetapparaat-robotmanipulator) only says that the deductible applies, so check with each insurer. The rule is [the simplest aid that fits](https://www.hulpmiddelenwijzer.nl/proces/arm-en-handondersteuning). About [150 arm supports and robot arms a year](https://journals.sagepub.com/doi/10.3233/TAD-210335) are supplied, by the researchers' estimate.
- **Netherlands, care homes:** the home pays for [shared equipment from its own budget](https://zorgkantoor.nl/themas/hulpmiddelen-in-de-wlz). Insurance [often won't pay for a robot arm there](https://www.hulpmiddelenwijzer.nl/proces/arm-en-handondersteuning), so the home itself is the customer.
- **Portugal:** the state system SAPA [pays in full when nobody else does](https://tecnimoove.com/guia-sapa-2026-comparticipacao-produtos-apoio/), but the money runs short. In a survey of care homes, [only 9.1%](https://www.dn.pt/sociedade/portugal-sem-vagas-para-idosos-70-dos-lares-com-lotao-esgotada-preos-mdios-superam-os-1900) had a state agreement or support, so most would pay from their own income.
- **France:** the health authority [recommended paying for Jaco](https://www.has-sante.fr/upload/docs/evamed/CNEDIMTS-7742_JACO_7742_11%20mars%202025_avis.pdf), but I couldn't confirm that payment has started.
- **Families:** the likely buyers for company at home, as with Ato.

**Market size:** wheelchair arms earned [$13.6 million in 2025, growing about 12% a year](https://www.gminsights.com/industry-analysis/wheelchair-mounted-robotic-arm-market), says one research firm. That is small, which is why the wider group matters. As an illustration only: one €5,000 arm per 100 people in care homes would be about €6.4 million in the Netherlands and €5.3 million in Portugal.

## 13. Approval and standards

The arm is most likely in the simplest medical class in the EU (class I) and in Australia. The class in South Africa isn't confirmed. This isn't legal advice. The full list is in [the safety plan](https://claude.ai/artifact/9Aacy6dJtxfKSL1V9xJYbo).

| Standard | What it covers |
|---|---|
| ISO 14971 | Finding and reducing risks |
| IEC 60601-1 | Electrical safety of medical equipment, with parts for radio noise and home use |
| IEC 62304 | How medical software is developed |
| IEC 62366-1 | Testing that people can use it safely |
| ISO 13485 | The company's quality system; a certificate isn't required for class I in the EU or Australia |

One technical file can serve all three markets. NAICS, which came up in the call, is a code for industries and not a safety standard.

## 14. What I'd do next

1. **Talk to 4 care homes, 3 wheelchair users and 3 stroke survivors**, or their therapists. Care homes win if 2 of 4 can name three residents who can ask for a drink but can't lift it, and would host a trial.
2. **Ask each care home to count** how many drinks staff help with in a day and how many minutes each takes. That replaces our biggest guess.
3. **Ask Sielo and Yuna for a demo or join their lists**, so you see prices and dates first.
4. **Prove reliability:** 95 of 100 drinks fetched on the real arm before any user trial. This is my proposed bar.
5. **After the first European interviews,** talk to one Australian dealer.
6. **After the first prototype works,** design a wheelchair version on a sliding lift. You decided to leave it out of the first prototype.

**If you only open five links:** [Sielo](https://www.sielorobotics.com/), [Yuna](https://yunarobotics.com/), [Tessa](https://www.tessa.care/), [Navel](https://www.navelrobotics.com/) and [Obi](https://meetobi.com/).

## 15. What changed since the earlier research

- **Obi costs far more than I told you.** I had $4,500 to $5,950. US shops now list it at about $11,500 to $12,950, and an Austrian shop at €10,667 before tax. This makes your €5,000 target look better.
- **Yuna Robotics is a new rival.** Its idea is very close to ours.
- **The wheelchair arm market is $13.6 million a year (2025)**, not the "about $10 million" I used before.
- **The wheelchair group may be much bigger than I told you.** I used a 2024 French estimate of 1,850 people. The same French health authority raised it to [at most 15,000 in March 2025](https://www.has-sante.fr/upload/docs/evamed/CNEDIMTS-7742_JACO_7742_11%20mars%202025_avis.pdf), and says that may be too high.
- **France had not started paying for Jaco when I said it had.** The authority recommended it, but the official order wasn't published by March 2025. I couldn't find one since. There is also no "under 60" rule, as I had said.
- **ElliQ's own shop now says $49.99 to $59.99 a month**, plus a $249.99 joining fee.
- **Version 2 adds** your comments, Sielo as main competitor, care time saved, Australia and South Africa, Tessa's background and standards. Tessa's price is now the €84 a month in the insurers' document, not about €1,400 a year.
