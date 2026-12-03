/** Full-height streaming chat with provider/model selection. */

import { useEffect, useRef, useState } from "react";

import { nexus } from "../lib/api";
import type { ChatMessage, ModelInfo, ProviderInfo } from "../lib/types";
import { Button, EmptyState, Select, TextArea, useToast } from "../components/ui";

export default function ChatScreen() {
  const { notify } = useToast();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");
  const [streaming, setStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const logRef = useRef<HTMLDivElement | null>(null);

  // Load the provider catalogue once and pick a sensible default.
  useEffect(() => {
    let cancelled = false;
    nexus.providers
      .list()
      .then((list) => {
        if (cancelled) return;
        setProviders(list);
        const preferred =
          list.find((p) => p.is_default) ?? list.find((p) => p.enabled) ?? list[0];
        if (preferred) setProvider(preferred.id);
      })
      .catch((err: unknown) => {
        if (!cancelled) notify(err instanceof Error ? err.message : String(err), "error");
      });
    return () => {
      cancelled = true;
    };
  }, [notify]);

  // Whenever the provider changes, reload its models and reset the model.
  useEffect(() => {
    if (!provider) {
      setModels([]);
      setModel("");
      return;
    }
    const info = providers.find((p) => p.id === provider);
    let cancelled = false;
    nexus.providers
      .models(provider)
      .then((list) => {
        if (cancelled) return;
        setModels(list);
        setModel(info?.default_model ?? list[0]?.id ?? "");
      })
      .catch((err: unknown) => {
        if (!cancelled) notify(err instanceof Error ? err.message : String(err), "error");
      });
    return () => {
      cancelled = true;
    };
  }, [provider, providers, notify]);

  // Keep the transcript pinned to the newest message.
  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  const send = async () => {
    const text = input.trim();
    if (!text || streaming) return;

    const userMsg: ChatMessage = { role: "user", content: text };
    const history = [...messages, userMsg];
    setInput("");
    setMessages([...history, { role: "assistant", content: "" }]);
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await nexus.chat.stream(
        { messages: history, provider: provider || undefined, model: model || undefined },
        (event) => {
          if (event.type === "delta") {
            const chunk = event.content;
            setMessages((current) => {
              const next = [...current];
              const last = next[next.length - 1];
              if (last) next[next.length - 1] = { ...last, content: last.content + chunk };
              return next;
            });
          } else if (event.type === "error") {
            notify(event.error ?? "stream error", "error");
          }
          // "start" and "done" need no explicit handling.
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as { name?: string } | null)?.name !== "AbortError") {
        notify(err instanceof Error ? err.message : String(err), "error");
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const stop = () => abortRef.current?.abort();

  const clear = () => setMessages([]);

  return (
    <div className="chat" style={{ height: "100%" }}>
      <div className="chat__log" ref={logRef}>
        <div className="chat__inner">
          {messages.length === 0 ? (
            <EmptyState
              icon="◈"
              title="Start a conversation"
              hint="Ask Nexus anything. Pick a provider and model below."
            />
          ) : (
            messages.map((m, index) => {
              const isUser = m.role === "user";
              const typing =
                streaming && !isUser && index === messages.length - 1 && m.content === "";
              return (
                <div key={index} className={`msg ${isUser ? "msg--user" : "msg--assistant"}`}>
                  <div className="msg__avatar">{isUser ? "You" : "N"}</div>
                  <div className="msg__body">
                    {typing ? (
                      <span className="typing">
                        <i />
                        <i />
                        <i />
                      </span>
                    ) : (
                      m.content
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      <div className="chat__composer">
        <div className="chat__composer-inner">
          <TextArea
            className="grow"
            style={{ minHeight: 48, maxHeight: 200 }}
            rows={1}
            value={input}
            placeholder="Ask Nexus…  (Enter to send · Shift+Enter for newline)"
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send();
              }
            }}
          />
          <div className="col" style={{ gap: 8 }}>
            <div className="row">
              <Select
                value={provider}
                onChange={(e) => setProvider(e.target.value)}
                style={{ width: 170 }}
              >
                {providers.length === 0 ? <option value="">(no providers)</option> : null}
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </Select>
              <Select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                style={{ width: 170 }}
              >
                {models.length === 0 ? (
                  <option value="">{provider ? "(no models)" : "(pick provider)"}</option>
                ) : null}
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name || m.id}
                  </option>
                ))}
              </Select>
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <Button
                variant="ghost"
                size="sm"
                onClick={clear}
                disabled={streaming || messages.length === 0}
              >
                Clear
              </Button>
              {streaming ? (
                <Button variant="danger" onClick={stop}>
                  Stop
                </Button>
              ) : (
                <Button variant="primary" onClick={() => void send()} disabled={!input.trim()}>
                  Send
                </Button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
