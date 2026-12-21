"""Goodbye detection. Run from agent/:  uv run python test_goodbye.py"""

from goodbye import is_only_goodbye, wants_to_end

ENDS = [
    "Goodbye.", "Good bye", "Bye bye!", "Okay, thank you, goodbye.", "Bye, Haya. Have a nice day!", "I have to go now.",
    "Thanks, I need to leave.", "I want to stop the interview.", "Can we end the interview here?", "Let's stop here.",
    "Please end the interview now", "See you later.", "I'd like to end this interview, thank you.", "I want to say goodbye",
    "I used Docker for that. Goodbye.", "so we deployed it on GCP thank you goodbye",
    "I don't know, goodbye.",
]
GOES_ON = [
    "We had to say goodbye to the old system.", "The team had to say goodbye", "The script prints goodbye.",
    "I would stop the container and restart it.", "Then the training has to stop.", "I had to go through the logs.",
    "I decided to end the training early.", "We leave the encoder frozen.", "Thank you.", "Okay, thanks.",
    "I don't know.", "Can you repeat the question?", "The API returns a bye message to the client.",
    "I want to finish the interview strong, so let me explain.", "First you stop here and check the metrics.",
    "I don't want to stop the interview",
]
ANSWER_THEN_BYE = ["I don't know, goodbye.", "I used Docker for that. Goodbye.", "so we deployed it on GCP thank you goodbye"]

bad = [f"should end:   {t!r}" for t in ENDS if not wants_to_end(t)]
bad += [f"should go on: {t!r}" for t in GOES_ON if wants_to_end(t)]
bad += [f"has an answer: {t!r}" for t in ANSWER_THEN_BYE if is_only_goodbye(t)]
bad += [f"only goodbye: {t!r}" for t in ENDS if t not in ANSWER_THEN_BYE and not is_only_goodbye(t)]
print("\n".join(bad) or f"all {len(ENDS) + len(GOES_ON)} phrases ok")
raise SystemExit(bool(bad))
