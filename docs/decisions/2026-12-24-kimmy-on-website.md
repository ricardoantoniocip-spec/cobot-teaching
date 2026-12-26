# 2026-12-24: Kimmy goes online at robotonic.eu/kimmy, recorded voice plus Claude chat

**What:** Visitors can talk to Kimmy in the simulation, in English, Dutch and Portuguese. The voice is recorded in advance. Claude picks which recorded sentence to say, at most 1,000 answers a month. Cost: EUR 0, on the free Netlify plan.

**Why:** Ricardo wants people to meet Kimmy before the hardware exists, with a voice that sounds human. He chose this option over a paid live voice.

**Good to know:** the page shares 300 free credits a month with the rest of robotonic.eu (https://www.netlify.com/pricing/). When they run out, the whole site goes offline until the next month. Each deploy uses 15.

**Voice (24 Dec):** Ricardo tried it on his iPhone and chose voice 2 ("george"). The other two are off the page. He heard Kimmy only through the earpiece, so the page now closes the microphone and asks for the loud speaker before he talks.

**Voices to Google on iPhones (24 Dec):** Ricardo chose this on a decision card. The page records each sentence on iPhones and iPads, and in browsers without speech recognition, and Google's Gemini turns it into text. This ends the promise that we never receive voices: visitors are told and must agree first, we keep nothing, and Google says it keeps recordings up to 55 days to check for misuse (https://ai.google.dev/gemini-api/docs/abuse-monitoring). Why: Safari's own speech recognition stops hearing people after a few turns (https://bugs.webkit.org/show_bug.cgi?id=321436). Limit: 1,500 sentences a month, on the free Netlify credits. What would change it: Apple fixes Safari, or a speech program that runs well on the phone itself.

**Still open:** Ricardo checks the conversation and the loud speaker on his iPhone; a test on an Android phone.

**What would change it:** many visitors (then the paid Netlify plan), or people finding the recorded sentences too limited (then a paid live voice).
