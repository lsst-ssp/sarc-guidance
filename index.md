---
layout: default
title: "Rubin's implementation of the MPC's SARC process: guidance for submitting Rubin (X05) Solar System discoveries"
eyebrow: "Rubin Observatory · Solar System · X05"
byline: "Mario Jurić, Rubin Solar System Pipelines lead and Rubin's SARC contact"
---

Rubin's alert stream is public and its data releases are open to Rubin data rights holders, and many groups (broker teams, individual researchers, and others) are now finding moving objects in them. This is very welcome!

For many, the natural next step is to submit their findings to the Minor Planet Center (MPC) for inclusion in their databases. This post explains how Rubin is implementing the new MPC guidance for community submissions of archival data, through its Singletons and Archival Observations Committee (SARC) process, and what that means for anyone reporting Rubin (X05) observations to the MPC.

## What has changed at the MPC

Public archives keep growing, and tools for searching them are now widely available. As a result, the MPC has received many more submissions of archival observations, and checking their quality has become a challenge for everyone involved. To address this, the MPC and the MPC User Group established the Singletons and Archival Observations Committee (SARC): https://docs.minorplanetcenter.net/mpc-ops-docs/data-and-services/sarc/

Under this process, community submissions of data from a listed archive are reviewed by an expert (usually that archive's SARC contact) before they go to the MPC. Rubin (X05) is the largest of these archives. That means part of the job of judging whether a linkage is real now falls to us. The guidance below is Rubin's response to that new responsibility: our way of helping the community keep submitting the most interesting discoveries to the MPC now, while we also build tools that can fully handle this at Rubin's scale in the future.

## How Rubin is implementing the MPC guidance

Until more automated tools are in place, Rubin will assist the community's submissions of Rubin data to the MPC by manually vetting the submissions on a best-effort basis, and prioritizing them as follows:

- **✅ Unusual and time-sensitive objects:** these get priority. Examples include PHA and impactor candidates, unusual NEOs, interstellar objects, active or cometary objects, dwarf-planet candidates, very distant objects, and objects on unusual orbits. They can be sourced from the data releases or the alert stream. If submitting these, a strong case must be made for the timeliness and urgency of their submission to the MPC (most typically, enabling follow-up campaigns). We will vet these individually and as quickly as possible, typically within days.
- **✅ Linkages from Rubin data releases (DP1 and DP2):** Unlike the alert stream (next bullet), DP1 and DP2 are fixed datasets whose characteristics, including false-positive rates we already understand well, so linkages from them are much easier to vet. Still, because of limited resources, we note that vetting these may take weeks to months.
- **❌ General submissions from the alert stream:** we ask the community to hold off on asking us to vet linkages of non-urgent objects made from the alert stream. Submitting high quality linkages from the Rubin alert stream that meet all MPC criteria is particularly challenging. Because of Rubin's observing pattern, individual tracklets are often short and hard to confirm and the techniques to link and confirm them are still fairly new. The prompt data are also still evolving, including the upcoming switch to DECam-based templates (which may change the behavior of false-positive rates and the data in general). We apply the same precautions to Rubin's own submissions (including ample visual confirmation of candidates), which is why our pipelines still report to the MPC in periodic batches rather than in real time. Since those already vet the same data, we don't have the resources to duplicate that work by also vetting daily community submissions.
- **❌ Your own measurements of Rubin images:** To meet the MPC threshold for inclusion, precise astrometry from Rubin images requires specialized expertise and tools. For now, please submit only detections from the Rubin catalogs and alert stream, as published. If an exceptionally important object needs a new measurement from the images, please contact us at [mjuric@uw.edu](mailto:mjuric@uw.edu).
- **❌ Known objects:** We ask the community not to submit these to the MPC, unless there is a strong science motivation to do so (at the same level of urgency as for "Unusual and time-sensitive objects").

None of this limits what can be discovered or published with Rubin data. Results can be shared through journals, arXiv, and other channels as usual. This guidance covers only how Rubin carries out its SARC role to help the community meet the MPC's criteria for accepting submissions to the MPC.

## What to send

For a SARC review, please answer the following questions:

- **Question 1: Describe a clear scientific justification.** Provide one or two sentences on the work you are doing, and any urgency associated with the request.
- **Question 2: Describe your linking technique (ideally supported by a published peer reviewed paper), orbit fitting (tools used, results), and the assessment of false-positive rates for each linkage.** This is the <u>critical</u> element of your submission: the MPC is primarily concerned with minimizing the number of false linkages and contamination of their orbit catalog; please provide evidence that your linkages are real. At Rubin, we typically aim between 1/1,000 to 1/10,000 false linkage rate for MPC submissions.

To guide your submission, these are the typical minimum characteristics of linkages that we can vet and that the MPC may accept.

Linkages must comply with the MPC's [ITF-to-ITF linking rules](https://docs.minorplanetcenter.net/mpc-ops-docs/identifications/acceptance-criteria/), plus:

- Every submitted night is a tracklet: at least two detections, the first and last of them at least 1.2″ apart. The orbit fitted to the submitted observations must fit them well (χ²/dof ≤ 2). A linkage with only three tracklets must also be supported by at least two other nights, each no more than 10 nights before the first or after the last of the three, with a detection within 0.6″ of the position predicted by the orbit fitted to the three tracklets alone. These supporting detections are evidence only: list them in the file you send to us, but don't include them in the file to be submitted to the MPC.
- OR, for TNOs (an orbit with a ≥ 30 au, or an unbound orbit at least 30 au from the Sun), nights with a single detection may be included. The linkage must contain a span whose first and last nights are fewer than 30 nights apart, holding at least 8 observations on at least 6 nights, and the orbit must fit them well (χ²/dof ≤ 2).

Exceptions are possible for unusual objects or linkages, such as linkages that combine data from several surveys, or extremely urgent objects (e.g. same-night imminent impactor tracklets or recoveries). These take more effort to vet, so they must come with a rationale for their urgency. Please exercise judgement and don't overload our team.

In addition, don't include known objects; please verify this before submitting.

Passing our vetting does not guarantee that the MPC will accept a submission. Our decision is advisory, and the MPC makes the final call.

## ADES format

Please send observations as ADES PSV (version 2022), using values copied from the Rubin catalogs / alert stream as published. The astrometry and photometry are Rubin's; only the linkage is yours, so don't submit your own re-measurements under X05. At this time, we are not able to vet community re-measurements of Rubin image data.

**Header**

- **observatory:** mpcCode X05, name Vera C. Rubin Observatory.
- **submitter:** your own name and institution. Please don't use "V. Rubin LSST", which is Rubin's own program code.
- **observers:** Vera C. Rubin Observatory. **measurers:** you, plus anyone who did the linking.
- **telescope:** as in the example below.
- **software:** astrometry and photometry are "LSST Science Pipelines"; objectDetection is the name and version of your linking software.
- **fundingSource**, and a **comment** naming the data product you used (for example, "Rubin DP2 DiaSources").

**Columns**

<div class="scroll" markdown="1">

| Column | What to put |
| --- | --- |
| trkSub | Up to 8 characters, unique to you (use a personal prefix), never reused for a different object. |
| mode, stn | CCD, X05 |
| obsTime | Exposure midpoint in UTC, to the millisecond, with a trailing Z (YYYY-MM-DDTHH:MM:SS.sssZ). The Rubin catalogs give midpointMjdTai, so convert TAI to UTC properly (for example with astropy); treating TAI as UTC is a 37-second error and will be rejected. |
| ra, dec | Decimal degrees, as in the catalog, with exactly 8 decimals |
| rmsRA, rmsDec | Arcseconds (catalog errors × 3600), as published, with exactly 4 decimals; rmsRA is the RA·cos(dec) error. Don't add a floor: we add the systematic error floor ourselves. |
| rmsCorr | ra\_dec\_Cov / (raErr · decErr), with exactly 4 decimals; blank if unavailable |
| astCat | Gaia3 |
| mag, rmsMag | PSF magnitude and its error, as published, with exactly 3 and 4 decimals. Don't add a floor: we add it ourselves. |
| band | Lu, Lg, Lr, Li, Lz or Ly (not plain letters) |
| photCat | LSST2502 |
| obsSubID | The Rubin source id with its data product, as LSST-\<product>-\<id>, where the product is one of DP1-DS, DP1-S, DP2-DS, DP2-S (DiaSources and Sources of Data Previews 1 and 2), AP-DS or AP-S (the alert-production DiaSources and Sources). For example LSST-AP-DS-170046089977660741. Required: it lets us match each row to its source. |

</div>

No other columns, except an optional remarks.

Leave a value blank if it wasn't measured; **never** fill in an estimate.

The submission site (below) checks every file against these requirements and the linkage rules above. You can also check a file yourself before submitting, with our checker, [rubin-sarc-check](https://github.com/lsst-ssp/sarc-guidance#check-your-linkages).

**Example** (real Rubin DP2 detections under placeholder trkSubs. AA00001 follows the first rule: four nights with two detections each, over 7 days. AA00002 is a TNO, a ≈ 40 au, and follows the second: 10 detections on 6 nights within 15 days, two of them single-detection nights):

```text
# version=2022
# observatory
! mpcCode X05
! name Vera C. Rubin Observatory
# submitter
! name A. Astronomer
! institution Example University
# observers
! name Vera C. Rubin Observatory
# measurers
! name A. Astronomer
# telescope
! design Modified Paul-Baker
! aperture 8.4
! detector CCD
! name Simonyi Survey Telescope - LSSTCam
# software
! astrometry LSST Science Pipelines
! photometry LSST Science Pipelines
! objectDetection example-linker v1.0
# fundingSource National Science Foundation; Department of Energy
# comment
! line Rubin DP2 Sources
trkSub |mode|stn|obsTime                 |ra          |dec         |rmsRA |rmsDec|rmsCorr|astCat|mag   |rmsMag|band|photCat |obsSubID
AA00001| CCD|X05|2025-11-15T01:57:09.545Z|  4.03074230|-39.70818066|0.0215|0.0270|-0.1025| Gaia3|22.942|0.0423|  Lg|LSST2502|LSST-DP2-S-746067029673903933
AA00001| CCD|X05|2025-11-15T03:19:44.885Z|  4.03296607|-39.68921123|0.0518|0.0537| 0.1712| Gaia3|22.414|0.0705|  Li|LSST2502|LSST-DP2-S-746067043875293136
AA00001| CCD|X05|2025-11-17T02:40:03.120Z|  4.15072679|-39.03381539|0.0365|0.0427| 0.0752| Gaia3|22.960|0.0505|  Lg|LSST2502|LSST-DP2-S-746075835949647047
AA00001| CCD|X05|2025-11-17T03:00:55.955Z|  4.15153583|-39.02891777|0.0866|0.0634|-0.1484| Gaia3|22.239|0.0786|  Li|LSST2502|LSST-DP2-S-746075838634002599
AA00001| CCD|X05|2025-11-19T03:05:02.806Z|  4.30511724|-38.35094916|0.0791|0.0758|-0.3794| Gaia3|22.878|0.0998|  Lg|LSST2502|LSST-DP2-S-746084616498577866
AA00001| CCD|X05|2025-11-19T04:20:21.092Z|  4.30907561|-38.33291049|0.1947|0.2072|-0.1805| Gaia3|22.060|0.0527|  Li|LSST2502|LSST-DP2-S-746084628980827940
AA00001| CCD|X05|2025-11-22T02:50:42.155Z|  4.59587613|-37.31820629|0.0255|0.0250| 0.1563| Gaia3|22.654|0.0376|  Lg|LSST2502|LSST-DP2-S-746097819760200598
AA00001| CCD|X05|2025-11-22T03:16:00.870Z|  4.59759156|-37.31199509|0.0449|0.0434| 0.2728| Gaia3|22.147|0.0610|  Li|LSST2502|LSST-DP2-S-746097823786730637
AA00002| CCD|X05|2025-07-05T08:40:56.216Z|300.36067433|-31.89282893|0.0919|0.0779|-0.2575| Gaia3|22.271|0.0959|  Li|LSST2502|LSST-DP2-S-745482179134881991
AA00002| CCD|X05|2025-07-05T09:15:09.492Z|300.36001294|-31.89306672|0.7408|0.7156|-0.0517| Gaia3|22.286|0.1730|  Lz|LSST2502|LSST-DP2-S-745482185577332912
AA00002| CCD|X05|2025-07-07T03:03:43.727Z|300.30792448|-31.90652339|0.1256|0.1278| 0.2379| Gaia3|22.132|0.1695|  Lz|LSST2502|LSST-DP2-S-745490919698466501
AA00002| CCD|X05|2025-07-08T01:18:33.239Z|300.27991323|-31.91360812|0.1269|0.1249|-0.0520| Gaia3|22.275|0.2131|  Lz|LSST2502|LSST-DP2-S-745495291195556367
AA00002| CCD|X05|2025-07-08T01:55:05.222Z|300.27914488|-31.91376234|0.3967|0.4410| 0.3715| Gaia3|22.023|0.1513|  Li|LSST2502|LSST-DP2-S-745495297638007113
AA00002| CCD|X05|2025-07-14T08:33:18.077Z|300.08657633|-31.95964746|0.1672|0.1399| 0.3465| Gaia3|22.232|0.1821|  Lz|LSST2502|LSST-DP2-S-745521756596865440
AA00002| CCD|X05|2025-07-18T08:14:55.183Z|299.96243487|-31.98657191|0.2464|0.2706|-0.6806| Gaia3|22.392|0.1058|  Li|LSST2502|LSST-DP2-S-745539336406043189
AA00002| CCD|X05|2025-07-18T08:56:02.817Z|299.96154381|-31.98675889|0.0859|0.0888|-0.2371| Gaia3|22.725|0.1216|  Lr|LSST2502|LSST-DP2-S-745539343519582153
AA00002| CCD|X05|2025-07-20T08:42:19.746Z|299.89933629|-31.99955397|0.0810|0.0935|-0.0798| Gaia3|23.265|0.1188|  Lg|LSST2502|LSST-DP2-S-745548135459194828
AA00002| CCD|X05|2025-07-20T09:16:02.090Z|299.89853668|-31.99965314|0.0679|0.0694|-0.0137| Gaia3|22.540|0.0960|  Lr|LSST2502|LSST-DP2-S-745548141901646255
```

## How to send

Please submit through [Rubin's SARC submission site](https://usdf-rsp-dev.slac.stanford.edu/verify-discovery/); any GitHub account can log in. Upload your ADES PSV file, and the site checks it against the requirements and linkage rules above, and every detection against Rubin's database. If every linkage passes, you get back the files to submit, signed by Rubin, and you send them to the MPC as described [below](#sending-the-signed-files-to-the-mpc). Scripts and AI agents can do the same from the command line ([below](#for-scripts-and-agents)).

If some linkages fail but you believe they merit an exception (see above), ask for a review from the file's page. Answer the two questions under [What to send](#what-to-send) and attach any supporting material. A reviewer will approve and sign the file, ask you a question, or decline, and we'll email you when they do. Detections that don't match Rubin's database can't be reviewed: correct the file and upload it again.

For anything the site can't take, such as linkages that combine data from several surveys, or new measurements of an exceptionally important object, please email [mjuric@uw.edu](mailto:mjuric@uw.edu).

### Sending the signed files to the MPC

1. Submit each signed file, unchanged, through the MPC's ADES form, [submit_psv](https://minorplanetcenter.net/submit_psv), and note the submission ID it gives you. Any change to a signed file, even to its line endings, breaks the signature.
2. Open a ticket at the MPC Help Center, under [General Support › Other questions](https://mpc-service.atlassian.net/servicedesk/customer/portal/13/create/144), asking the MPC to accept them: give the submission IDs, say that Rubin's SARC checker checked and signed the files, and attach them. Then share the ticket with mjuric@astro.washington.edu (Share, on the ticket's page), so we can confirm the signatures to the MPC. The site gives you the ticket's text, ready to paste: on the upload's page, and as `NAME.ticket.txt` from `--sign`.
3. Keep your original file: it is the complete record.

The MPC is still deciding how it will accept signed files, so these steps may change. This page, and what `--sign` prints, always have the current ones.

### For scripts and agents

A script or an AI agent can check and sign a file with the checker's `--sign` option. It uploads the file to the submission site, waits for the site's check, and writes the signed files:

```sh
pip install git+https://github.com/lsst-ssp/sarc-guidance
rubin-sarc-check linkages.psv          # optional: check it here first
rubin-sarc-check linkages.psv --sign   # the site's check; if every linkage passes, the signed files
```

It writes `linkages.signed.psv` and, if some linkages are TNOs, `linkages.signed.tno.psv`: `--psv-out` chooses the names. It then prints how to send them to the MPC (above: *Sending the signed files to the MPC*) and writes `linkages.ticket.txt`, the MPC ticket's text, ready to paste. Opening the ticket needs a person: the MPC's form has a CAPTCHA. The signed files are a subset ready for the MPC, not a replacement for your file: they leave out what the MPC can't take yet, the single nights of linkages that are not TNOs. Keep your original file, and publish the original wherever you publish the discovery (Skydex, for example).

`--sign` needs a GitHub login, which the site uses only to learn your username. It uses `$GITHUB_TOKEN`, `$GH_TOKEN` or the GitHub CLI's login (`gh auth login`), in that order. Without the CLI, create a token at <https://github.com/settings/personal-access-tokens/new>, give it no permissions (it then can't read or change anything), and `export GITHUB_TOKEN=<the token>`. When you log in to the site with the same GitHub account, you see these uploads there too, and can ask for a review from a file's page.

It exits with 0 if the files were signed; 1 if some linkages fail (nothing is signed; it prints them, with the file's page); 2 if the file could not be checked (it says why); 3 without a GitHub login; 4 to try again later (a limit was reached, or the site is unavailable). Ask the user before running it: it sends the file to Rubin.

## What's next

To scale up our part of the SARC process, the submission site (above) now checks submissions against quality criteria agreed with the MPC and signs those that pass, and we'll keep extending what it can check. We also remain part of the broader discussion on how data are submitted to the MPC, including at the MPC User Group (with the next meeting January 19–20, 2027). We'll post an update here as things develop.

Thank you to everyone who has sent in candidates so far! Most of what we've reviewed has been fantastic work, and we appreciate your patience while we build a more automated process that meets the new MPC SARC requirements. In the meantime, keep up the good work: the alert stream remains public, the data releases remain open to data rights holders, and journals, arXiv, or even the web remain open for publishing your results!
