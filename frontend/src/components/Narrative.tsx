import { useEffect, useRef } from "react";
import type { Explanation, Sentence, Topic } from "../api/explanations";

const topics: [Topic, string][] = [
  ["skills", "How your skills line up"],
  ["interests", "How it relates to what you chose"],
  ["work", "What the work involves"],
  ["preparation", "What you could explore next"],
  ["resources", "Where you could learn"],
];

const said: Record<string, string> = {
  "confirmed skill": "You confirmed this skill.",
  "not mentioned": "You haven’t mentioned this.",
  "not yet": "You said not yet.",
  "not sure": "You said you’re not sure.",
};

/** Sentences by Gemini, each above the text it was checked against. The check compares words, so
 *  the reader needs both. */
export function Narrative({ result: { narrative = [], withheld } }: { result: Explanation }) {
  const heading = useRef<HTMLHeadingElement>(null);
  // The button that asked for this is gone now, so the keyboard continues here.
  useEffect(() => heading.current?.focus(), []);
  const left = topics.find(([id]) => id === withheld);
  return (
    <section className="stack narrative" aria-labelledby="narrative-title">
      <h4 id="narrative-title" ref={heading} tabIndex={-1}>
        Written by Google Gemini
      </h4>
      <p className="quiet">
        This server compared the words of each sentence with the sources below it. That catches
        invented names, numbers and promises, but a sentence can still be wrong, so check it
        against its source.
      </p>
      {topics.map(([id, title]) => {
        const sentences = narrative.filter((s) => s.topic === id);
        return (
          sentences.length > 0 && (
            <section key={id} className="stack stack-sm">
              <h5>{title}</h5>
              <ul className="claims">
                {sentences.map((s, i) => (
                  <li key={i}>
                    <p>{s.text}</p>
                    <Sources sentence={s} />
                  </li>
                ))}
              </ul>
            </section>
          )
        );
      })}
      {left && (
        <p className="quiet">
          The part “{left[1]}” didn’t pass the check, so it isn’t shown.
        </p>
      )}
    </section>
  );
}

const Sources = ({ sentence }: { sentence: Sentence }) => (
  <ul className="cited" aria-label="Sources">
    {sentence.sources.map(({ text, note, student, reference, url }, i) => (
      <li key={i} className="fine">
        {url ? (
          <a href={url} target="_blank" rel="noreferrer">
            {text}
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        ) : (
          <q>{text}</q>
        )}
        {note ? ": " : " "}
        {note && `${note.replace(/\.$/, "")}. `}
        {student && `${said[student] ?? `You chose this as your ${student}.`} `}
        {reference &&
          reference.source_file +
            (reference.source_row === null ? "" : `, row ${reference.source_row}`)}
      </li>
    ))}
  </ul>
);
