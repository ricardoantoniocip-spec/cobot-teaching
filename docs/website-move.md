# Moving robotonic.eu to a free host (ready, not done)

**When:** around 10 January 2027, decided by Ricardo on 25 December 2026. Until then nothing changes on the live site or the domain.

**Why:** Netlify's free plan has 300 credits a month, all used in December. At zero the site goes offline. After the move, every Kimmy link opens the free app and the website itself is only a page with pictures and one film.

**Host: Render, free Hobby plan.** 5 GB of traffic a month and 2 domains (https://render.com/pricing). The page with its film is 3.5 MB, so that is roughly 1,400 full visits. With no card on the account, going over it stops the site for the rest of that month (https://render.com/docs/free), so it isn't unlimited either. Render calls Hobby a plan for personal projects and prototypes, but its pricing page doesn't rule out a company site.

**Why not the others:** Cloudflare Pages has no traffic limit, but robotonic.eu itself (without www) needs the whole DNS moved there, mail records included (https://developers.cloudflare.com/pages/platform/custom-domains/). GitHub Pages isn't meant for running an online business (https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits). Hugging Face asks for a paid plan for an own domain (https://huggingface.co/docs/hub/spaces-custom-domain).

## Part 1: put the copy online (changes nothing on robotonic.eu)
Needs this branch merged into main first.
1. Open https://dashboard.render.com, sign up with GitHub, skip any request for a card.
2. New > Static Site, and pick `cobot-teaching`.
3. Fill in: name `robotonic`; branch `main`; build command `sh website-assistive/build_static.sh public`; publish directory `public`. Then Deploy Static Site.
4. Open the `….onrender.com` address it shows. Check the page, the film and both "Talk to Kimmy" links.

## Part 2: move the domain (about 5 minutes, then a short wait)
1. Render: the site's Settings > Custom Domains > add `robotonic.eu`. Add `www.robotonic.eu` if it isn't added by itself.
2. Namecheap: Domain List > Manage (robotonic.eu) > Advanced DNS > Host Records. Take a screenshot first.
3. Delete the **ALIAS** record with host `@` (value `apex-loadbalancer.netlify.com`). Add an **A Record**: host `@`, value `216.24.57.1`, TTL 1 min.
4. Change the **CNAME** record with host `www`: value = the `….onrender.com` address, without https://.
5. Leave everything else: all MX records, every TXT record and `zmail._domainkey`. That is your email.
6. Render: press Verify next to both domains. The first minutes can show a security warning until its certificate is ready.

Records from https://render.com/docs/configure-namecheap-dns.

**Back to Netlify:** put back ALIAS `@` = `apex-loadbalancer.netlify.com` and CNAME `www` = `robotonic.netlify.app`. Leave the Netlify project in place for that.

After the move, every change merged into main goes online by itself.
