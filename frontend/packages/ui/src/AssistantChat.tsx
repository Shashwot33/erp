import { useState, type FormEvent } from "react";

import "./assistant.css";

export type AssistantAnswer = {
  topic: string;
  destination: string;
  balance_paisa: string | null;
  attendance: Record<string, number> | null;
};

type Entry = { question: string; answer?: AssistantAnswer; failed?: boolean };

type Props = {
  labels: {
    title: string;
    intro: string;
    question: string;
    send: string;
    thinking: string;
    clear: string;
    failed: string;
    open: string;
  };
  suggestions: string[];
  ask: (question: string) => Promise<AssistantAnswer>;
  describe: (answer: AssistantAnswer) => string;
  open: (destination: string) => void;
};

export function AssistantChat({ labels, suggestions, ask, describe, open }: Props) {
  const [question, setQuestion] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]);
  const [pending, setPending] = useState(false);

  async function send(text: string) {
    const prompt = text.trim();
    if (!prompt || pending) return;
    setQuestion("");
    setPending(true);
    try {
      const answer = await ask(prompt);
      setEntries((history) => [...history, { question: prompt, answer }]);
    } catch {
      setEntries((history) => [...history, { question: prompt, failed: true }]);
    } finally {
      setPending(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void send(question);
  }

  return (
    <section className="assistant-chat" aria-label={labels.title}>
      <div className="assistant-header">
        <div><h2>{labels.title}</h2><p>{labels.intro}</p></div>
        {entries.length > 0 && (
          <button type="button" className="assistant-secondary" disabled={pending} onClick={() => { setEntries([]); setQuestion(""); }}>
            {labels.clear}
          </button>
        )}
      </div>
      {entries.length === 0 && (
        <div className="assistant-suggestions">
          {suggestions.map((text) => (
            <button type="button" className="assistant-secondary" key={text} disabled={pending} onClick={() => void send(text)}>
              {text}
            </button>
          ))}
        </div>
      )}
      <div role="log" aria-label={labels.title} className="assistant-transcript">
        {entries.map((entry, index) => (
          <div className="assistant-turn" key={index}>
            <p className="assistant-question">{entry.question}</p>
            <div className="assistant-answer">
              <p>{entry.failed ? labels.failed : entry.answer ? describe(entry.answer) : ""}</p>
              {entry.answer?.destination && (
                <button type="button" className="assistant-secondary" onClick={() => { if (entry.answer?.destination) open(entry.answer.destination); }}>{labels.open}</button>
              )}
            </div>
          </div>
        ))}
        {pending && <p role="status">{labels.thinking}</p>}
      </div>
      <form onSubmit={submit} className="assistant-form">
        <label>
          <span>{labels.question}</span>
          <input value={question} maxLength={500} onChange={(event) => setQuestion(event.target.value)} />
        </label>
        <button className="assistant-send" type="submit" disabled={pending || !question.trim()}>{labels.send}</button>
      </form>
    </section>
  );
}
