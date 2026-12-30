"""Isolated LLM foundation and service orchestration package (M1 + M2).

Decoupled from production detection endpoints and `assistant_service.py` to
prevent circular imports and preserve guided-local RAG behavior until M3.
"""

from app.services.llm.base_provider import (
    BaseLLMProvider,
    LLMAuthError,
    LLMConfigurationError,
    LLMError,
    LLMErrorCode,
    LLMGenerationRequest,
    LLMGenerationResult,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMValidationError,
    redact_secret_value,
)
from app.services.llm.confidence_assessor import (
    ConfidenceAssessment,
    ConfidenceAssessor,
    ConfidenceBand,
)
from app.services.llm.context_summarizer import (
    ContextSummarizer,
    SummaryResult,
)
from app.services.llm.conversation_memory import (
    ConversationMemoryManager,
    FollowupResolution,
    MemoryContextSnapshot,
    MemoryTurn,
    SessionMemoryRecord,
    get_conversation_memory_manager,
    resolve_followup_with_memory,
)
from app.services.llm.domain_router import (
    DomainRoute,
    DomainRouter,
    DomainRoutingDecision,
)
from app.services.llm.extended_cyber_knowledge import (
    ExtendedCyberEntry,
    ExtendedCyberFile,
    ExtendedCyberMatch,
    ExtendedCyberRetriever,
    format_extended_cyber_reply,
    get_extended_cyber_retriever,
    get_extended_kb_coverage,
    load_extended_cyber_knowledge,
)
from app.services.llm.fundamentals_knowledge import (
    FundamentalsEntry,
    FundamentalsFile,
    FundamentalsMatch,
    FundamentalsRetriever,
    format_fundamentals_reply,
    get_fundamentals_retriever,
    load_fundamentals,
)
from app.services.llm.general_knowledge import (
    GeneralKnowledgeEntry,
    GeneralKnowledgeFile,
    GeneralKnowledgeMatch,
    GeneralKnowledgeRetriever,
    format_general_knowledge_reply,
    get_general_knowledge_retriever,
    load_general_knowledge,
)
from app.services.llm.intent_classifier import (
    DomainCategory,
    UnifiedClassification,
    UnifiedIntentClassifier,
)
from app.services.llm.evidence_assembler import (
    AssembledEvidence,
    EvidenceAssembler,
    EvidenceItem,
    EvidenceSource,
)
from app.services.llm.project_knowledge_retriever import (
    ProjectKnowledgeEntry,
    ProjectKnowledgeRetriever,
    ProjectKnowledgeValidationError,
    ProjectRetrievalMatch,
    ProjectRetrievalResult,
    get_project_retriever,
    load_project_knowledge,
)
from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.gemini_service import (
    GeminiService,
    GeminiServiceStatus,
    build_gemini_service,
)
from app.services.llm.llm_orchestrator import (
    LLMConversationMessage,
    LLMOrchestrationRequest,
    LLMOrchestrationResponse,
    LLMOrchestrator,
    LLMUsageMetadata,
    build_llm_orchestrator,
)
from app.services.llm.grounding_validator import (
    GroundingValidationResult,
    GroundingValidator,
    SourceCategory,
    classify_and_dedupe_sources,
)
from app.services.llm.memory_sanitizer import (
    MemorySanitizationResult,
    sanitize_memory_text,
)
from app.services.llm.output_validator import OutputValidationResult, OutputValidator
from app.services.llm.prompt_builder import BuiltPrompt, PromptBuilder
from app.services.llm.provider_factory import (
    ProviderFactory,
    ProviderSelection,
    get_default_provider_factory,
)

__all__ = [
    "AssembledEvidence",
    "BaseLLMProvider",
    "BuiltPrompt",
    "ConfidenceAssessment",
    "ConfidenceAssessor",
    "ConfidenceBand",
    "ContextSummarizer",
    "ConversationMemoryManager",
    "DomainCategory",
    "DomainRoute",
    "DomainRouter",
    "DomainRoutingDecision",
    "EvidenceAssembler",
    "EvidenceItem",
    "EvidenceSource",
    "ExtendedCyberEntry",
    "ExtendedCyberFile",
    "ExtendedCyberMatch",
    "ExtendedCyberRetriever",
    "FollowupResolution",
    "FundamentalsEntry",
    "FundamentalsFile",
    "FundamentalsMatch",
    "FundamentalsRetriever",
    "GeminiProvider",
    "GeminiService",
    "GeminiServiceStatus",
    "GeneralKnowledgeEntry",
    "GeneralKnowledgeFile",
    "GeneralKnowledgeMatch",
    "GeneralKnowledgeRetriever",
    "GroundingValidationResult",
    "GroundingValidator",
    "LLMAuthError",
    "LLMConfigurationError",
    "LLMConversationMessage",
    "LLMError",
    "LLMErrorCode",
    "LLMGenerationRequest",
    "LLMGenerationResult",
    "LLMOrchestrationRequest",
    "LLMOrchestrationResponse",
    "LLMOrchestrator",
    "LLMProviderError",
    "LLMRateLimitError",
    "LLMTimeoutError",
    "LLMUsageMetadata",
    "LLMValidationError",
    "MemoryContextSnapshot",
    "MemorySanitizationResult",
    "MemoryTurn",
    "OutputValidationResult",
    "OutputValidator",
    "ProjectKnowledgeEntry",
    "ProjectKnowledgeRetriever",
    "ProjectKnowledgeValidationError",
    "ProjectRetrievalMatch",
    "ProjectRetrievalResult",
    "PromptBuilder",
    "ProviderFactory",
    "ProviderSelection",
    "SessionMemoryRecord",
    "SourceCategory",
    "SummaryResult",
    "UnifiedClassification",
    "UnifiedIntentClassifier",
    "build_gemini_service",
    "build_llm_orchestrator",
    "classify_and_dedupe_sources",
    "format_extended_cyber_reply",
    "format_fundamentals_reply",
    "format_general_knowledge_reply",
    "get_conversation_memory_manager",
    "get_default_provider_factory",
    "get_extended_cyber_retriever",
    "get_extended_kb_coverage",
    "get_fundamentals_retriever",
    "get_general_knowledge_retriever",
    "get_project_retriever",
    "load_fundamentals",
    "load_general_knowledge",
    "load_project_knowledge",
    "redact_secret_value",
    "resolve_followup_with_memory",
    "sanitize_memory_text",
]
