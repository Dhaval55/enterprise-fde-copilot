import FeedbackButtons from "./FeedbackButtons";

export default function Message({ message, isUser, citations, threadId }) {
  return (
    <div className={`mb-3 sm:mb-4 flex gap-2 sm:gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`min-w-0 max-w-[88%] sm:max-w-[85%] p-2.5 sm:p-3 rounded-2xl shadow-sm ${
          isUser
            ? "bg-blue-600 text-white text-right"
            : "bg-white text-gray-900 border border-gray-200"
        }`}
      >
        <div className="prose-sm text-[13px] sm:text-sm leading-relaxed break-words whitespace-pre-wrap">{message}</div>

        {!isUser && citations && citations.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {citations.map((c, i) => (
              <span
                key={i}
                className="text-[10px] px-2 py-0.5 rounded bg-blue-100 text-blue-700 border border-blue-200"
              >
                {c.title}
              </span>
            ))}
          </div>
        )}

        {!isUser && threadId && (
          <div className="mt-3 flex items-center justify-end gap-2">
            <FeedbackButtons threadId={threadId} />
          </div>
        )}
      </div>
    </div>
  );
}
