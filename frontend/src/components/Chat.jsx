import { useState, useEffect, useRef } from "react";
import { sendChat, approveRefund } from "../lib/api";
import Message from "./Message";
import HitlCard from "./HitlCard";

export default function Chat() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [hitl, setHitl] = useState(null); // { orderId, amount, threadId, message, response }
  const [threadId] = useState(() => "thread-" + Math.random().toString(36).slice(2));
  const [listening, setListening] = useState(false);
  const [voiceSupported, setVoiceSupported] = useState(true);
  const [speaking, setSpeaking] = useState(false);
  const recognitionRef = useRef(null);
  const speechInputRef = useRef("");
  const voicesRef = useRef([]);
  const messagesContainerRef = useRef(null);

  useEffect(() => {
    const container = messagesContainerRef.current;
    if (container) {
      container.scrollTop = container.scrollHeight;
    }
  }, [messages, hitl, streaming]);

  useEffect(() => {
    if (!("speechSynthesis" in window)) return undefined;

    const loadVoices = () => {
      voicesRef.current = window.speechSynthesis.getVoices();
    };

    loadVoices();
    window.speechSynthesis.addEventListener("voiceschanged", loadVoices);

    return () => {
      window.speechSynthesis.removeEventListener("voiceschanged", loadVoices);
      window.speechSynthesis.cancel();
    };
  }, []);

  useEffect(() => {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    setVoiceSupported(Boolean(SpeechRecognition));

    if (!SpeechRecognition) {
      return undefined;
    }

    const recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.lang = "en-US";
    recognitionRef.current = recognition;

    recognition.onstart = () => setListening(true);
    recognition.onend = () => setListening(false);
    recognition.onerror = (event) => {
      console.error("Speech recognition error:", event.error);
      setListening(false);
    };

    recognition.onresult = (event) => {
      let transcript = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        transcript += event.results[i][0].transcript;
      }
      const prefix = speechInputRef.current;
      setInput(prefix ? `${prefix} ${transcript}` : transcript);
    };

    return () => {
      recognition.abort();
      recognitionRef.current = null;
      window.speechSynthesis?.cancel();
    };
  }, []);

  const toggleVoiceInput = () => {
    const recognition = recognitionRef.current;
    if (!recognition) return;

    if (listening) {
      recognition.stop();
      return;
    }

    speechInputRef.current = input.trim();
    recognition.start();
  };

  const toggleReadAloud = () => {
    if (!("speechSynthesis" in window)) return;

    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }

    const latestAssistantMessage = [...messages]
      .reverse()
      .find((message) => !message.isUser && message.message);

    if (!latestAssistantMessage) return;

    const plainText = latestAssistantMessage.message
      .replace(/[*#`]/g, "")
      .replace(/\s+/g, " ")
      .trim();

    const voices = voicesRef.current.length
      ? voicesRef.current
      : window.speechSynthesis.getVoices();

    const priorityPatterns = [
      "google us english",
      "google uk english female",
      "natural",
      "microsoft aria",
      "microsoft jenny",
    ];

    const preferredVoice =
      priorityPatterns
        .map((pattern) =>
          voices.find((voice) =>
            voice.name.toLowerCase().includes(pattern)
          )
        )
        .find(Boolean) ||
      voices.find((voice) => voice.lang?.toLowerCase().startsWith("en")) ||
      null;

    const utterance = new SpeechSynthesisUtterance(plainText);
    utterance.lang = "en-US";
    utterance.rate = 1.0;
    utterance.pitch = 1.0;
    if (preferredVoice) utterance.voice = preferredVoice;
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
    setSpeaking(true);
  };

  const welcome =
    "Hello! I'm your support co-pilot. I can help with order status, refunds, and policy questions. Try asking about ORD-1001, ORD-1002, or ORD-1003.";

  useEffect(() => {
    setMessages([
      {
        id: 0,
        message: welcome,
        isUser: false,
        citations: [],
        threadId,
      },
    ]);
  }, [threadId]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!input.trim() || streaming) return;

    const userMessage = input;
    setInput("");
    const userMessageId = Date.now();
    const assistantId = userMessageId + 1;
    setMessages((prev) => [
      ...prev,
      { id: userMessageId, message: userMessage, isUser: true },
    ]);

    setStreaming(true);
    setHitl(null);

    let assistantText = "";
    let assistantCitations = [];

    try {
      await sendChat(
        userMessage,
        threadId,
        (text) => {
          assistantText += text;
          setMessages((prev) => {
            const idx = prev.findIndex((m) => m.id === assistantId);
            if (idx !== -1) {
              const next = [...prev];
              next[idx] = { ...next[idx], message: assistantText };
              return next;
            }
            return [
              ...prev,
              {
                id: assistantId,
                message: assistantText,
                isUser: false,
                citations: [],
                threadId,
              },
            ];
          });
        },
        (event) => {
          if (event.type === "hitl_required") {
            const hitlMessage =
              event.response || event.message || "This refund requires human approval.";
            setHitl({
              orderId: event.order_id,
              amount: event.amount,
              threadId: event.thread_id,
              message: event.message || hitlMessage,
              response: hitlMessage,
            });
            setStreaming(false);
            setMessages((prev) => {
              const idx = prev.findIndex((m) => m.id === assistantId);
              if (idx !== -1) {
                const next = [...prev];
                next[idx] = {
                  ...next[idx],
                  message: hitlMessage,
                  citations: [],
                  threadId: event.thread_id,
                };
                return next;
              }
              return [
                ...prev,
                {
                  id: assistantId,
                  message: hitlMessage,
                  isUser: false,
                  citations: [],
                  threadId: event.thread_id,
                },
              ];
            });
          } else if (event.type === "complete") {
            assistantCitations = event.citations || [];
            const finalMessage =
              event.response || assistantText || "No response was returned by the server.";
            setMessages((prev) => {
              const idx = prev.findIndex((m) => m.id === assistantId);
              if (idx !== -1) {
                const next = [...prev];
                next[idx] = {
                  ...next[idx],
                  message: finalMessage,
                  citations: event.citations || [],
                  threadId: event.thread_id,
                };
                return next;
              }
              return [
                ...prev,
                {
                  id: assistantId,
                  message: finalMessage,
                  isUser: false,
                  citations: event.citations || [],
                  threadId: event.thread_id,
                },
              ];
            });
          }
        }
      );
    } catch (err) {
      console.error("Chat error:", err);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== assistantId),
        {
          id: assistantId,
          message: "Sorry, I'm having trouble connecting. Please try again.",
          isUser: false,
          citations: [],
        },
      ]);
    } finally {
      setStreaming(false);
    }
  };

  const handleApprove = async () => {
    if (!hitl) return;
    setStreaming(true);
    try {
      const res = await approveRefund(hitl.threadId, true);
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          message: res.response,
          isUser: false,
          citations: res.citations || [],
          threadId: hitl.threadId,
        },
      ]);
    } catch (err) {
      console.error("Approve error:", err);
    } finally {
      setHitl(null);
      setStreaming(false);
    }
  };

  const handleReject = async () => {
    if (!hitl) return;
    setStreaming(true);
    try {
      const res = await approveRefund(hitl.threadId, false);
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now(),
          message: res.response,
          isUser: false,
          citations: res.citations || [],
          threadId: hitl.threadId,
        },
      ]);
    } catch (err) {
      console.error("Reject error:", err);
    } finally {
      setHitl(null);
      setStreaming(false);
    }
  };

  return (
    <div className="flex flex-col h-screen overflow-hidden">
      <header className="bg-blue-700 text-white px-3 py-3 sm:px-6 sm:py-4 shadow">
        <div className="max-w-4xl mx-auto flex items-center gap-3">
          <div className="w-8 h-8 shrink-0 bg-blue-400 rounded-lg flex items-center justify-center text-white font-bold text-sm">
            AI
          </div>
          <div>
            <h1 className="font-semibold text-base sm:text-lg">FDE Support Co-pilot</h1>
            <p className="text-[11px] sm:text-xs text-blue-200">E-commerce Support & Operations</p>
          </div>
        </div>
      </header>

      <main
        ref={messagesContainerRef}
        className="flex-1 min-h-0 overflow-y-auto p-3 sm:p-4 md:p-6"
      >
        <div className="max-w-3xl mx-auto">
          <div className="space-y-2">
            {messages.map((m) => (
              <Message
                key={m.id}
                message={m.message}
                isUser={m.isUser}
                citations={m.citations}
                threadId={m.threadId}
              />
            ))}
            {hitl && (
              <HitlCard
                orderId={hitl.orderId}
                amount={hitl.amount}
                onApprove={handleApprove}
                onReject={handleReject}
              />
            )}
          </div>

          {streaming && !hitl && (
            <div className="mt-2 flex gap-2">
              <span className="flex h-4 w-4 rounded-full bg-blue-600">
                <span className="flex h-2 w-2 rounded-full bg-blue-400 mx-auto mt-1 animate-pulse" />
              </span>
              <span className="text-sm text-gray-500">Assistant is typing…</span>
            </div>
          )}
        </div>
      </main>

      <footer className="border-t bg-white px-2 py-2 sm:px-4 sm:py-3 shadow-sm">
        <div className="max-w-3xl mx-auto">
          <form onSubmit={handleSubmit} className="flex gap-1.5 sm:gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about orders, refunds, or policies…"
              disabled={streaming || hitl !== null}
              className="min-w-0 flex-1 px-3 py-2.5 sm:px-4 rounded-xl border border-gray-300 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none disabled:opacity-60"
            />
            {voiceSupported && (
              <button
                type="button"
                onClick={toggleVoiceInput}
                disabled={streaming || hitl !== null}
                aria-label={listening ? "Stop voice input" : "Start voice input"}
                title={listening ? "Listening... click to stop" : "Voice input"}
                className={`shrink-0 px-2.5 py-2.5 sm:px-3 rounded-xl border transition disabled:opacity-50 ${
                  listening
                    ? "bg-red-100 border-red-300 text-red-700"
                    : "bg-white border-gray-300 text-gray-700 hover:bg-gray-100"
                }`}
              >
                {listening ? (
                  <span className="text-xs">Listening...</span>
                ) : (
                  <span aria-hidden="true">🎙</span>
                )}
              </button>
            )}
            <button
              type="button"
              onClick={toggleReadAloud}
              disabled={messages.length <= 1}
              aria-label={speaking ? "Stop reading response" : "Read assistant response aloud"}
              title={speaking ? "Stop reading" : "Read last response aloud"}
              className={`shrink-0 px-2.5 py-2.5 sm:px-3 rounded-xl border transition disabled:opacity-50 ${
                speaking
                  ? "bg-blue-100 border-blue-300 text-blue-700"
                  : "bg-white border-gray-300 text-gray-700 hover:bg-gray-100"
              }`}
            >
              {speaking ? "Stop 🔊" : "🔊"}
            </button>
            <button
              type="submit"
              disabled={!input.trim() || streaming || hitl !== null}
              className="shrink-0 px-3 py-2.5 sm:px-6 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-xl font-medium transition shadow"
            >
              Send
            </button>
          </form>
        </div>
      </footer>
    </div>
  );
}
