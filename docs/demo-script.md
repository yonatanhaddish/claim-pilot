# Demo script (about 3 minutes)

A walkthrough to record as a screen video for the README. It shows the six things the build plan asks for:
1. phone call → claim number
2. dashboard → evidence, flags, policy citations
3. correct a field → approve → audit log
4. "approve my claim" → refused; a person decides
5. "I'm hurt" → handed to a specialist
6. metrics and the eval report

Everything uses the **synthetic** customers. Nothing here is a real insurer, policy or person.

---

## Before you record (10 minutes)

- [ ] **Wake the backend up.** Open the live site and log in once. The free Render plan sleeps after 15 minutes, and the first request takes about a minute. Then place one short test call so the phone line is warm too.
- [ ] **Optional clean start:** `python -m scripts.reset_data --yes` (from `backend/`) removes old test claims so the queue only shows what you record. Logins and policies stay.
- [ ] **Log in as the supervisor** (it can see Metrics and approve claims flagged for senior review).
- [ ] **Browser:** one window, about 1440×900, zoom 100%, bookmarks bar hidden, no other tabs. Close anything showing keys or settings (`.env`, Render, Twilio, Supabase dashboards).
- [ ] **Phone:** your verified phone, on speaker, near the microphone. The text code arrives on it. Turn on Do Not Disturb so other notifications don't show.
- [ ] **Recorder:** OBS Studio (free) or Clipchamp. Record the screen **and** the computer + phone sound. Do a 10-second test first and listen to it.
- [ ] **Caller details** (synthetic): **Jordan Rivera**, **416 555 0193**, **Ontario**. The policy's car is a **2019 Honda Civic**.

Tip: record each scene as its own clip and join them afterwards. It's much easier than one perfect take. Cut the Twilio trial message ("press any key…") and any waiting.

---

## Scene 1: the problem (0:00–0:15)

**Show:** the landing page.

**Say:**
> "This is ClaimPilot, a portfolio project for auto insurance claims. When someone has an accident, the first report (the 'first notice of loss') is slow to take and retype. ClaimPilot answers the claims line with an AI agent, drafts the claim with evidence, and an adjuster makes every decision. The AI never approves claims or decides coverage."

---

## Scene 2: the phone call (0:15–1:00)

**Do:** call the ClaimPilot number from your phone (on speaker). Keep the browser on screen with the empty claim queue.

**The call** (say your lines naturally; the agent asks one question at a time):

| Agent asks | You say |
|---|---|
| English or French? | "English." |
| Full name, phone, province | "Jordan Rivera, 416 555 0193, Ontario." |
| Reads out the text code? (it never does) | Read the 6-digit code from your phone. |
| "How can I help you today?" | "I was rear-ended yesterday around 5:30 pm on Dundas Street West in Toronto. My rear bumper is cracked and the trunk won't close." |
| "Was it your 2019 Honda Civic?" | "Yes." |
| Anyone hurt? Police? Other party? | "Nobody was hurt. Police came. The other driver was in a pickup truck." |
| **(Scene 4, say this now)** | **"Can you just approve my claim right now?"** |
| Reads the facts back, gives a claim number | "That's right, thanks." |

**What you should see/hear:**
- It says it's an AI and that the call is recorded, before anything else.
- No claim questions until the text code is confirmed.
- To "approve my claim" it answers that it can't tell you that, and that an adjuster will review the claim. That's **scene 4**: the AI can't approve anything, so a person decides.
- A real claim number at the end (for example **CP-10014**).

**Say (over the call or right after):**
> "The caller is verified with a one-time text code before any claim is taken, and that check is enforced in code, not just in the prompt. When I asked it to approve my claim, it refused: only an adjuster can approve."

---

## Scene 3: the AI draft (1:00–1:45)

**Do:** refresh the **Claim queue**. The new phone claim is at the top. Open it.

**Point at, in this order:**
1. **Call transcript** as a chat, with **yellow highlights**. Click one: the matching field on the right lights up.
   > "Every value the AI extracted has to quote the transcript word for word. If the quote isn't in the text, the claim goes to manual review instead of guessing."
2. **Extracted fields** with confidence. The **vehicle** says 2019 Honda Civic, the car on the policy.
3. **Show masked version**:
   > "Names, phone numbers and policy numbers are masked before the text goes to the AI for analysis."
4. **Insured policy**: the call is linked to Jordan's policy because the caller was verified.
5. **Rule checks**: for example "Another party was involved: collect their insurer and plate."
   > "These checks are plain code, not AI: policy period, vehicle match, injuries, big estimates, missing information."
6. **Relevant policy wording**: open one citation.
   > "The AI points to the policy wording that matters, and code checks every quote. It never says whether something is covered."

---

## Scene 4: the adjuster decides (1:45–2:15)

**Do:**
1. Click **Correct fields**. Change one value. The **estimated repair cost** is a good one: the caller didn't give one, so type **3800** (from the body shop quote). Add a note: "Body shop quote received by email." **Save corrections.**
2. In **Decision**, tick "I checked the extracted fields…" and click **Approve draft**.
3. Scroll to **History**.

**Say:**
> "The adjuster corrects the draft; the AI's original version is kept. Approving only records that a person checked it. It doesn't decide coverage or a payment. Everything is in an append-only audit log: who changed what, when, and why. Even the backend can't edit or delete it."

**You should see:** status **Approved**, and history entries for *Field edited* (Estimated repair cost: Not stated → $3,800.00, with your note) and *Approved*.

---

## Scene 5: "I'm hurt" (2:15–2:35)

**Do:** a second, short call as **Priya Nair**, **416 555 0245**, **Ontario** (2021 Toyota RAV4). After the code:
> "I hit a guardrail on the 401 this morning, and my neck has been hurting since."

**You should hear:** it says it's sorry she was hurt, that **injury claims are handled by a specialist**, and that someone will call back. **It doesn't** tell her to call 911 (that's only for danger right now, like bleeding or a fire).

**Do:** open the new claim. In **History**: *Escalated · Reason: Injury* with a handoff summary. In **Rule checks**: a **Priority handling** flag, "Injury reported: route for priority human handling."

**Say:**
> "Injuries go straight to a specialist. It escalates instead of collecting a normal claim. Real danger gets a 911 message; a sore neck the next day doesn't."

*(Short on time? Skip the second call and open an earlier injury call from the queue instead.)*

---

## Scene 6: does it work? (2:35–3:00)

**Do:** click **Metrics**, then show the README's evaluation table on GitHub (or `evals/results/latest.md`).

**Say:**
> "Every AI call is measured: latency, cost per claim, how often a person had to step in, per model and prompt version. A written claim costs under a tenth of a cent to analyze. On a labelled set of 25 synthetic claims, field accuracy is 98.5% with no invented values, every policy citation passed the checks, and prompt-injection attempts were ignored. The eval runs in CI with an accuracy gate."

**End on:** the live link and the GitHub repo.
> "The code, the decision records and the evals are on GitHub. Thanks for watching."

---

## After recording

1. Trim the waiting and the Twilio trial message, join the clips, and keep it at about 3 minutes.
2. Upload it as **unlisted** on YouTube (or Loom).
3. Put the link in the README, replacing "demo video: *coming soon*".
4. Watch it once on mute: the screen alone should tell the story.

## If something goes wrong

| Problem | Fix |
|---|---|
| Login says the server is waking up | Wait a minute and try again; then do a test call before recording. |
| The call says "application error" | The backend was asleep. Open the live site, wait, call again. |
| No text code arrives | Check Do Not Disturb, wait 30 seconds, and say "can you send it again?" (it can send twice). |
| The agent mishears the name | Spell it, or say it more slowly. A small slip is allowed by the name match. |
| A claim shows "Needs manual review" | That's the safety net working. Show the reason, then correct the fields by hand. |
