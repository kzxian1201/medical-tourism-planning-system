// frontend/components/displays/ChatHistory.tsx
import React, { useRef, useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import PlanSummaryDisplay from './PlanSummaryDisplay';
import { ChatMessage, InterruptData } from '../../types/agent';

interface ChatHistoryProps {
  messages: ChatMessage[];
  streamingContent: string;
  isLoading: boolean;
  agentStatus: string;
  interruptData: InterruptData | null;
  onDecision: (decision: any) => void;
}

const ChatHistory: React.FC<ChatHistoryProps> = ({ messages, streamingContent, isLoading, agentStatus, interruptData, onDecision }) => {
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [copiedId, setCopiedId] = useState<number | null>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingContent, agentStatus, interruptData]);

  const handleCopy = (text: string, id: number) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const renderMessage = (msg: ChatMessage) => {
    const isUser = msg.sender === 'user';
    const msgText = typeof msg.content === 'string' ? msg.content : JSON.stringify(msg.content);
    
    return (
      <div key={msg.id} className={`flex w-full mb-6 ${isUser ? 'justify-end' : 'justify-start'}`}>
        <div className={`relative p-4 rounded-2xl shadow-lg backdrop-blur-md max-w-[85%] group
          ${isUser ? 'bg-emerald-600/20 border border-emerald-500/30 text-white rounded-tr-sm' : 'bg-gray-800/60 border border-gray-700/50 text-gray-200 rounded-tl-sm'}`}>
            
            <div className="prose prose-invert prose-sm max-w-none leading-relaxed pr-6">
              <ReactMarkdown>{msgText}</ReactMarkdown>
            </div>

            <button
              onClick={() => handleCopy(msgText, msg.id)}
              className="absolute top-2 right-2 p-1.5 rounded-lg bg-black/40 backdrop-blur-md border border-white/10 text-gray-400 hover:text-white hover:bg-black/60 opacity-0 group-hover:opacity-100 transition-all duration-200"
              title="Copy message"
            >
              {copiedId === msg.id ? (
                <span className="text-emerald-400">✓</span>
              ) : (
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" /></svg>
              )}
            </button>
        </div>
      </div>
    );
  };

  return (
    <div className="flex-1 overflow-y-auto p-4 md:p-6 custom-scrollbar scroll-smooth">
      {messages.map(msg => renderMessage(msg))}

      {(isLoading || streamingContent) && (
        <div className="flex w-full mb-6 justify-start">
          <div className="p-4 rounded-2xl rounded-tl-sm shadow-[0_0_15px_rgba(52,211,153,0.1)] backdrop-blur-md max-w-[85%] bg-gray-900/80 border border-emerald-500/30 text-gray-100 relative overflow-hidden">
            
            <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-emerald-400 to-transparent opacity-50 animate-[scan_2s_ease-in-out_infinite]" />

            {agentStatus && (
              <div className="flex items-center text-emerald-400 text-[11px] font-mono mb-3 uppercase tracking-widest border-b border-emerald-500/20 pb-2">
                <span className="relative flex h-2 w-2 mr-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
                </span>
                {agentStatus}
              </div>
            )}
            <div className="prose prose-invert prose-sm max-w-none text-gray-300">
              <ReactMarkdown>{streamingContent}</ReactMarkdown>
              <span className="inline-block w-2 h-4 bg-emerald-400 animate-pulse ml-1 align-middle"></span>
            </div>
          </div>
        </div>
      )}

      {interruptData && (
        <div className="mt-6 animate-in fade-in slide-in-from-bottom-8 duration-700">
            <PlanSummaryDisplay
                content={{ planning_type: interruptData.planning_type, payload: interruptData }}
                onSelect={(decision) => onDecision(decision)}
            />
        </div>
      )}
      <div ref={messagesEndRef} className="h-4" />
    </div>
  );
};

export default ChatHistory;