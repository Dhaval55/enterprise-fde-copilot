import { useState } from "react";
import { sendFeedback } from "../lib/api";

const ThumbsUpIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V9L4 13h7m0 0l3-3m-3 3v3l-3 3m0 0V13" />
  </svg>
);

const ThumbsDownIcon = () => (
  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 14V15l3-3-3-3v2m0 0V13m0 0l-3 3m3-3V9m0 0V7m0 0l3 3m-3 3V5" />
  </svg>
);

export default function FeedbackButtons({ threadId }) {
  const [sent, setSent] = useState(null); // true | false | null

  const handleVote = async (score) => {
    try {
      await sendFeedback(threadId, score, "");
      setSent(score === 1);
    } catch (err) {
      console.error("Feedback error:", err);
    }
  };

  if (sent !== null) {
    return (
      <div className="flex items-center gap-1 text-xs text-gray-500">
        <span className="text-yellow-500">★</span>
        <span>Feedback recorded</span>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-2">
      <button
        onClick={() => handleVote(1)}
        className="p-1.5 hover:bg-yellow-100 rounded text-yellow-600 transition"
        title="Helpful"
      >
        <ThumbsUpIcon />
      </button>
      <button
        onClick={() => handleVote(0)}
        className="p-1.5 hover:bg-red-100 rounded text-red-600 transition"
        title="Not helpful"
      >
        <ThumbsDownIcon />
      </button>
    </div>
  );
}
