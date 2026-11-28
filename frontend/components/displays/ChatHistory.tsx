// frontend/components/displays/ChatHistory.tsx
// The Concierge thread (doc 06 §4). Lanes: assistant, you, decision record, working.
// Phase 4: the assistant writes on the glass itself (no bubble, no repeated name label);
// your messages sit on mist; decisions are marginal notes on a sage rule.
// Option cards are not shown here: decisions live in the workspace. The hook's own
// message texts are shown unchanged (e.g. "I have selected: X", E04 TC-10).
import React, { useEffect, useRef, useState } from 'react';
import { CircleCheck, RefreshCw, Copy, Check } from 'lucide-react';
import { ChatMessage } from '../../types/agent';
import { isDecisionRecord } from '../workspace/journey';

interface ChatHistoryProps {
  messages: ChatMessage[];
  streamingContent: string;
  isLoading: boolean;
  agentStatus: string;
  children?: React.ReactNode;
}

// Raw tool lines ("Using <tool name>...") are folded into the last stage message.
const useStageText = (status: string) => {
  const last = useRef('');
  if (status && !status.startsWith('Using ')) last.current = status;
  if (!status) last.current = '';
  return status.startsWith('Using ') ? last.current || 'Working on it…' : status;
};

const WorkingDots: React.FC = () => (
  <span aria-hidden="true" className="inline-flex gap-1">
    {[0, 1, 2].map((i) => (
      <span key={i} className="h-1.5 w-1.5 rounded-full bg-gw-rain motion-safe:animate-gw-dot" style={{ animationDelay: `${i * 200}ms` }} />
    ))}
  </span>
);

// react-markdown is loaded on demand (only needed once the conversation starts). Until it
// arrives the text is shown as plain text, so nothing is hidden meanwhile.
type MarkdownComponent = React.ComponentType<{ children: string }>;
let markdownModule: Promise<MarkdownComponent> | null = null;
const loadMarkdown = () => (markdownModule ??= import('react-markdown').then((m) => m.default as MarkdownComponent));

const Markdown: React.FC<{ text: string }> = ({ text }) => {
  const [Md, setMd] = useState<MarkdownComponent | null>(null);
  useEffect(() => {
    let live = true;
    loadMarkdown().then((C) => { if (live) setMd(() => C); });
    return () => { live = false; };
  }, []);
  return (
    <div className="prose prose-gw prose-sm max-w-none text-body-s leading-relaxed text-gw-ink">
      {Md ? <Md>{text}</Md> : <p className="whitespace-pre-wrap">{text}</p>}
    </div>
  );
};

const AssistantMessage: React.FC<{ msg: ChatMessage }> = ({ msg }) => {
  const [copied, setCopied] = useState(false);
  const text = typeof msg.content === 'string' ? msg.content : JSON.stringify(msg.content);
  return (
    <li className="group relative pr-8 motion-safe:animate-gw-rise">
      <p className="sr-only">Concierge:</p>
      <Markdown text={text} />
      <button
        type="button"
        onClick={() => { navigator.clipboard?.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 2000); }}
        aria-label={copied ? 'Copied' : 'Copy message'}
        className="absolute right-0 top-0 flex h-8 w-8 items-center justify-center rounded-control text-gw-ink-soft opacity-0 transition-opacity duration-quick hover:text-gw-ink focus-visible:opacity-100 group-hover:opacity-100"
      >
        {copied ? <Check className="h-4 w-4" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />}
      </button>
    </li>
  );
};

const ChatHistory: React.FC<ChatHistoryProps> = ({ messages, streamingContent, isLoading, agentStatus, children }) => {
  const scrollRef = useRef<HTMLDivElement>(null);
  const stage = useStageText(agentStatus);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, streamingContent, agentStatus]);

  return (
    <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain scroll-smooth px-5 py-5">
      {children}
      <ol role="log" aria-live="off" aria-label="Conversation" className="space-y-6">
        {messages.map((msg) => {
          const text = typeof msg.content === 'string' ? msg.content : JSON.stringify(msg.content);
          if (msg.sender === 'user' && isDecisionRecord(text)) {
            const isRedo = text.includes('🔄') || text.startsWith('I have updated my request');
            return (
              <li key={msg.id} className="flex gap-2.5 border-l-2 border-gw-decision py-0.5 pl-3 motion-safe:animate-gw-rise">
                {isRedo ? <RefreshCw className="mt-1 h-4 w-4 shrink-0 text-gw-decision" aria-hidden />
                  : <CircleCheck className="mt-1 h-4 w-4 shrink-0 text-gw-decision" aria-hidden />}
                <div className="min-w-0">
                  <Markdown text={text} />
                  <p className="text-caption text-gw-decision">Recorded in this tab</p>
                </div>
              </li>
            );
          }
          if (msg.sender === 'user') {
            return (
              <li key={msg.id} className="ml-auto max-w-[85%] rounded-[16px] rounded-br-[6px] bg-gw-mist/90 px-3.5 py-2.5 shadow-[inset_0_0_0_1px_rgb(255_255_255/0.6)] motion-safe:animate-gw-rise">
                <p className="sr-only">You:</p>
                <p className="whitespace-pre-wrap text-body-s text-gw-ink">{text}</p>
              </li>
            );
          }
          return <AssistantMessage key={msg.id} msg={msg} />;
        })}

        {(isLoading || streamingContent) && (
          <li aria-busy={isLoading || undefined}>
            <p className="sr-only">Concierge:</p>
            {stage && (
              <p className="mb-2 flex items-center gap-2 text-body-s font-semibold text-gw-rain-deep">
                <WorkingDots /> {stage}
              </p>
            )}
            {streamingContent && <Markdown text={`${streamingContent} ▍`} />}
          </li>
        )}
      </ol>
    </div>
  );
};

export default ChatHistory;
