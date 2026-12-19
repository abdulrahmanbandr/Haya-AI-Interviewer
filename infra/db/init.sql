-- Interview transcripts. Runs once, when the Postgres volume is first created.
-- Privacy: no audio, no CV details, no names. Rows expire (see cleanup).

CREATE TABLE interviews (
    id            uuid PRIMARY KEY,
    started_at    timestamptz NOT NULL,
    ended_at      timestamptz NOT NULL,
    role_title    text NOT NULL,
    level         text,                      -- "0-1", "1-3", "3-5", "5+" (null for the default plan)
    questions     jsonb NOT NULL,            -- the planned questions, in order
    questions_asked int NOT NULL,
    end_reason    text NOT NULL,             -- plan finished / time limit / candidate ended / disconnected ...
    source        text NOT NULL,             -- "voice" or "text"
    expires_at    timestamptz NOT NULL DEFAULT now() + interval '30 days'
);

CREATE TABLE turns (
    interview_id  uuid NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,
    idx           int NOT NULL,              -- order in the conversation
    speaker       text NOT NULL CHECK (speaker IN ('interviewer', 'candidate')),
    text          text NOT NULL,
    spoken_at     timestamptz NOT NULL,
    question_idx  int,                       -- which planned question (1-based) this turn belongs to; null = intro
    interrupted   boolean NOT NULL DEFAULT false,
    PRIMARY KEY (interview_id, idx)
);

CREATE INDEX interviews_expires_at ON interviews (expires_at);
