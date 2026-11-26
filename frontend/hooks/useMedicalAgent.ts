// frontend/hooks/useMedicalAgent.ts
import { useState, useRef, useCallback, useContext, useEffect } from 'react';
import { ChatMessage, InterruptData, NextStepRequest, StreamEvent } from '../types/agent';
import { SessionContext } from '../contexts/SessionContext';
import { BackendError, messageForError, messageForStatus, postAsUser } from '../lib/backendClient';

const extractTokenChunk = (content: any): string => {
  if (!content) return '';
  if (typeof content === 'string') return content;
  
  try {
    return JSON.stringify(content);
  } catch (stringifyError) {
    console.warn('Failed to stringify token content:', stringifyError);
    return String(content);
  }
};

export const useMedicalAgent = (backendUrl: string) => {
  const { updateSessionState, getIdTokenFor, userId } = useContext(SessionContext) as any;
  
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [streamingContent, setStreamingContent] = useState<string>('');
  const [agentStatus, setAgentStatus] = useState<string>('');
  const [interruptData, setInterruptData] = useState<InterruptData | null>(null);
  
  // The server no longer has this session (or it is another account's).
  const [needsNewPlan, setNeedsNewPlan] = useState<boolean>(false);
  const [interruptedStep, setInterruptedStep] = useState<'medical_dept' | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);
  const previousUserRef = useRef<string | null>(userId ?? null);

  // Sign-out or account switch: stop reading the running answer and drop what is shown.
  useEffect(() => {
    const previous = previousUserRef.current;
    previousUserRef.current = userId ?? null;
    if (!previous || previous === userId) return;
    abortControllerRef.current?.abort();
    setMessages([]);
    setInterruptData(null);
    setStreamingContent('');
    setAgentStatus('');
    setNeedsNewPlan(false);
    setInterruptedStep(null);
  }, [userId]);

  // Handle User Action Messages
  const handleUserMessage = useCallback((userInput: string, isResume: boolean) => {
    if (!userInput) return;

    if (!isResume) {
      setMessages(prev => [...prev, { id: Date.now(), sender: 'user', content: userInput }]);
      return;
    }

    try {
      const parsed = typeof userInput === 'string' ? JSON.parse(userInput) : userInput;
      
      if (parsed.type === 'select') {
        const nameToDisplay = parsed.display_name || parsed.selected_id;
        setMessages(prev => [...prev, {
          id: Date.now(),
          sender: 'user',
          content: `I have selected: **${nameToDisplay}**`
        }]);
        return;
      }
      
      if (parsed.type === 'redo') {
        const deptNames: Record<string, string> = {
          'medical_dept': 'Medical Options',
          'travel_dept': 'Flight & Hotel Options',
          'logistics_dept': 'Logistics Options'
        };
        const deptName = deptNames[parsed.target_node] || 'Options';
        
        const content = parsed.supplemental_input
          ? `I have updated my request: **"${parsed.supplemental_input}"**\n\n🔄 *Please regenerate the ${deptName} based on this new information.*`
          : `🔄 *I want to regenerate the ${deptName}. Please search again.*`;
          
        setMessages(prev => [...prev, { id: Date.now(), sender: 'user', content }]);
      }
    } catch (e) {
      console.error('Error parsing resume action payload:', e);
      setMessages(prev => [...prev, { id: Date.now(), sender: 'user', content: `Action triggered.` }]);
    }
  }, []);

  // Handle individual parsed stream events (Complexity reduced significantly)
  const handleStreamEvent = useCallback((parsed: StreamEvent, currentText: string) => {
    switch (parsed.type) {
      case 'token':
        return currentText + extractTokenChunk(parsed.content);

      case 'status':
        setAgentStatus(parsed.content);
        return currentText;

      case 'interrupt': {
        const payload = parsed.data;
        setInterruptData(payload);
        setAgentStatus('Waiting for your approval...');
        if (payload.message) return currentText || payload.message;
        if (payload.output.length === 0) {
          return currentText || 'I need a few more details to proceed. Please provide the missing information below:';
        }
        return currentText || 'Here are the options I found. Please review them and pick one below:';
      }

      case 'interrupted':
        // The run stopped inside a step (NF-25): nothing to choose, only to run again.
        setInterruptedStep(parsed.step);
        setAgentStatus('');
        return currentText || parsed.content;

      case 'result':
        updateSessionState({ final_report: parsed.data });
        setAgentStatus('');
        return currentText;

      case 'error':
        return currentText ? `${currentText}\n\n${parsed.content}` : parsed.content;

      default:
        return currentText;
    }
  }, [updateSessionState]);

  // Main Stream Line Processor
  const processStreamLine = useCallback((line: string, currentText: string) => {
    const trimmedLine = line.trim();
    if (!trimmedLine.startsWith('data:')) return currentText;
    
    const dataStr = trimmedLine.substring(5).trim();
    if (!dataStr || dataStr === '[DONE]' || dataStr === '"[DONE]"') {
      return currentText;
    }

    try {
      const parsed = JSON.parse(dataStr) as StreamEvent;
      return handleStreamEvent(parsed, currentText);
    } catch (error) {
      console.debug('Skipped non-JSON stream chunk safely:', dataStr, error);
      return currentText;
    }
  }, [handleStreamEvent]);

  // Handle stream reading logic
  const readResponseStream = useCallback(async (response: Response, signal: AbortSignal) => {
    if (!response.body) throw new Error("No readable stream available");

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    let currentResponseText = '';

    while (true) {
      const { done, value } = await reader.read();
      // Aborted by a sign-out or account switch: what still arrives is not for this user.
      if (done || signal.aborted) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (line.trim() !== '') {
          currentResponseText = processStreamLine(line, currentResponseText);
          setStreamingContent(currentResponseText);
        }
      }
    }
    return currentResponseText;
  }, [processStreamLine]);

  const sendMessage = useCallback(async (userInput: string, currentSessionState: any, isResume: boolean = false) => {
    const sessionId = currentSessionState?.sessionId;
    if (!sessionId) {
      // Sharing one fallback id would mix different users' checkpoints.
      console.error('sendMessage called before a planning session was created');
      return;
    }
    if (currentSessionState.userId && currentSessionState.userId !== userId) {
      // A plan of the previous account; never sent with the new account's token.
      setNeedsNewPlan(true);
      setMessages(prev => [...prev, { id: Date.now(), sender: 'agent', content: messageForStatus(403) }]);
      return;
    }
    setIsLoading(true);
    setNeedsNewPlan(false);
    setInterruptedStep(null);
    setStreamingContent('');
    setAgentStatus(isResume ? 'Processing your choice...' : 'Thinking...');
    setInterruptData(null);
    
    handleUserMessage(userInput, isResume);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const payload: NextStepRequest = {
        session_id: sessionId,
        user_input: userInput || '',
        status: isResume ? 'resume' : 'active',
        session_state: {
          user_profile: currentSessionState?.profileData || {}
        }
      };

      // Who is asking comes from the token, so the body carries no user id.
      const response = await postAsUser(
        backendUrl, '/chat/stream', payload, getIdTokenFor(userId ?? null), controller.signal);

      const finalResponseText = await readResponseStream(response, controller.signal);

      if (finalResponseText && !controller.signal.aborted) {
        setMessages(prev => [
          ...prev,
          { id: Date.now() + 1, sender: 'agent', content: finalResponseText, is_streaming: false }
        ]);
      }

    } catch (error: any) {
      if (error.name !== 'AbortError' && !controller.signal.aborted) {
        console.error('Stream error:', error.name, error.status ?? '');
        if (error instanceof BackendError && (error.status === 403 || error.status === 404)) setNeedsNewPlan(true);
        setMessages(prev => [...prev, { id: Date.now(), sender: 'agent', content: messageForError(error) }]);
      }
    } finally {
      setIsLoading(false);
      setAgentStatus(prev => prev === 'Waiting for your approval...' ? prev : '');
      setStreamingContent('');
    }
  }, [backendUrl, handleUserMessage, readResponseStream, getIdTokenFor, userId]);

  return {
    messages, sendMessage, isLoading, streamingContent, agentStatus, interruptData, setInterruptData,
    needsNewPlan, setNeedsNewPlan, interruptedStep
  };
};