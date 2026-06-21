// Shared types between frontend and backend

export interface ResumeDoc {
  id: string;
  sections: Section[];
}

export interface Section {
  id: string;
  title: string;
  roles?: Role[];
}

export interface Role {
  id: string;
  title: string;
  company: string;
  bullets: Bullet[];
}

export interface Bullet {
  id: string;
  text: string;
  targetPath: string;
}

export interface ResumeFeedbackRevisionRequest {
  id: string;
  baseVersionId: string;
  compareVersionId: string;
  targetVersionId: string;
  lineStart: number;
  lineEnd: number;
  selectedText: string;
  instruction: string;
  baseSnapshot: string;
  compareSnapshot: string;
  createdAt: string;
}

export interface ResumeFeedbackRevisionResponse {
  requestId: string;
  targetVersionId: string;
  lineStart: number;
  lineEnd: number;
  proposedRevision: string;
  rationale: string;
  llmPayload: {
    task: 'resume_targeted_revision';
    responseFormat: Record<string, unknown>;
    messages: Array<{
      role: 'system' | 'user';
      content: string;
    }>;
  };
}

export type ResumeFeedbackThreadStatus = 'open' | 'applied';

export interface ResumeFeedbackThreadRecord {
  id: string;
  request: ResumeFeedbackRevisionRequest;
  revision: ResumeFeedbackRevisionResponse;
  status: ResumeFeedbackThreadStatus;
  previousText?: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface ResumeFeedbackThreadUpdate {
  status: ResumeFeedbackThreadStatus;
  previousText?: string | null;
}
