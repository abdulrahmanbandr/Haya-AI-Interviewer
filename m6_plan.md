# M6 plan: put Haya online, safely and cheaply

Status: proposed, on hold. Prices checked 2026-12-21.

## Where each part runs

| Part | Host | Cost |
|---|---|---|
| Website (Next.js) | Vercel, Hobby plan | $0 |
| API (reads CVs, grades) | Render | $0, but sleeps after 15 idle minutes and takes about 1 minute to wake; $7/month to stay awake |
| Voice agent | LiveKit Cloud, Build plan | $0 for 1,000 agent minutes a month (about 50 full interviews); may take 10-20 s to wake |

## Estimated AI cost of one full 20-minute interview

About $0.25. An estimate, not a measurement: M6 step 5 measures it.

| Service | Assumption | Cost |
|---|---|---|
| Fish, listening | $0.26 per hour from 1 January 2027 | ~$0.09 |
| Fish, speaking | ~4,000 characters at $15 per million | ~$0.06 |
| Interviewer (Llama 3.3 70B) | ~100,000 tokens at ~$0.6-0.7 per million | ~$0.07 |
| Questions and grading (DeepSeek) | ~10 calls | ~$0.02 |

50 interviews a month is roughly $12, plus $7 if the API stays awake.

## Steps

1. **Backup AI hosts** (skipped for now by choice). Try Groq first, then CoreWeave, then Amazon Bedrock, for the same Llama model.
2. **Invite codes.** Needed to upload a CV. Each code allows a set number of interviews (suggested: 3).
   Only codes and counts are stored, never anything about the candidate.
3. **Limits in code.** 2 interviews at once (Fish allows 5 connections, each interview uses 2),
   20 minutes maximum, a daily total (suggested: 10), and a limit on uploads per visitor.
4. **Limits at the providers (you do these).** A monthly spending limit on the OpenRouter key, and
   prepaid credit without auto top-up on Fish. LiveKit's free plan simply stops at its limit.
5. **Deploy** the three parts, allow only the real website address to call the API, then run a real
   interview online and measure its cost.
6. **README** with a diagram, screenshots and the problems solved, for your portfolio.

## You will need to

- Create Vercel and Render accounts, and put the code in a GitHub repository (private is fine).
- Enter the secret keys on those sites yourself. Never paste them in chat.

## Decisions

- API: free and slow to wake, or $7/month and always ready? Suggested: free first.
- Invite limits: 3 interviews per code and 10 a day?

## Watch out

- Groq has retired Llama 3.3 70B for its own free and developer customers (shutdown date 16 August 2026).
  It still works through OpenRouter today, but could stop. That is why backups come first, and why a
  Groq key of your own would not help.
- Vercel Hobby: check its terms before charging money for Haya.
