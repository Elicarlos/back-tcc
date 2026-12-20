import os
from pathlib import Path
from dotenv import load_dotenv

# Chaves ficam preferencialmente fora do projeto (que pode ser versionado ou sincronizado em nuvem).
# Quem é carregado primeiro vence: ambiente do sistema, depois o arquivo de segredos, depois o .env.
ARQUIVO_DE_SEGREDOS = Path(os.getenv("ESCREVA_SEGREDOS") or Path.home() / ".secrets" / "escreva" / "backend.env")
load_dotenv(ARQUIVO_DE_SEGREDOS, encoding="utf-8-sig")
load_dotenv()

def obter_languagetool_url():
    url = os.getenv("LANGUAGETOOL_URL")
    if url:
        return url
    if os.path.exists("/.dockerenv"):
        return "http://languagetool:8010"
    return "https://api.languagetool.org"

class Settings:
    LANGUAGETOOL_URL: str = obter_languagetool_url()
    LANGUAGETOOL_TIMEOUT: float = float(os.getenv("LANGUAGETOOL_TIMEOUT", "30.0"))
    
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    # Chaves extras do mesmo provedor, separadas por vírgula: usadas em rodízio quando a principal estourar a cota.
    GEMINI_API_KEYS_EXTRA: str = os.getenv("GEMINI_API_KEYS", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    ENABLE_LLM: bool = os.getenv("ENABLE_LLM", "true").lower() == "true"
    # Qual IA corrige: "gemini", "anthropic" ou "openai". Só a chave do provedor escolhido é usada.
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_API_KEYS_EXTRA: str = os.getenv("ANTHROPIC_API_KEYS", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_API_KEYS_EXTRA: str = os.getenv("OPENAI_API_KEYS", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-6-luna")
    # Quanto o modelo raciocina (Claude e OpenAI): low, medium ou high. Mais esforço custa mais.
    AI_EFFORT: str = os.getenv("AI_EFFORT", "medium").strip().lower()
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    # Sessão de quem entrou. Sem SESSION_SECRET o servidor sorteia uma chave a cada início.
    SESSION_SECRET: str = os.getenv("SESSION_SECRET", "")
    SESSAO_DIAS: int = int(os.getenv("SESSAO_DIAS", "7"))
    # Pedidos à IA por conta e por dia (uma correção usa 2). E-mails em ADMIN_EMAILS não têm limite.
    LIMITE_DIARIO_IA: int = int(os.getenv("LIMITE_DIARIO_IA", "30"))
    # Correções completas (com nota) que cada conta ganha ao entrar. Administradores não têm limite.
    CORRECOES_GRATIS: int = int(os.getenv("CORRECOES_GRATIS", "1"))
    ADMIN_EMAILS: tuple = tuple(e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip())
    # Rotas de escolas/turmas/atividades não têm autenticação própria: ficam desligadas até existir
    # essa autenticação. /essays tem a sua (exige sessão) e por isso é ligada sempre, à parte desta chave.
    ENABLE_ACCOUNT_API: bool = os.getenv("ENABLE_ACCOUNT_API", "false").lower() == "true"

    # S3 (ou compatível) pra guardar a foto da redação de quem entrega atividade escolar.
    S3_ENDPOINT: str = os.getenv("S3_ENDPOINT", "")
    S3_ACCESS_KEY: str = os.getenv("S3_ACCESS_KEY", "")
    S3_SECRET_KEY: str = os.getenv("S3_SECRET_KEY", "")
    S3_BUCKET_NAME: str = os.getenv("S3_BUCKET_NAME", "")
    S3_REGION: str = os.getenv("S3_REGION", "us-east-1")
    S3_PREFIX: str = os.getenv("S3_PREFIX", "escreva/redacoes").strip("/")

    @property
    def S3_DISPONIVEL(self) -> bool:
        return bool(self.S3_ENDPOINT and self.S3_ACCESS_KEY and self.S3_SECRET_KEY and self.S3_BUCKET_NAME)

    def _do_provedor(self, sufixo: str) -> str:
        if self.AI_PROVIDER not in ("gemini", "anthropic", "openai"):
            return ""
        return getattr(self, f"{self.AI_PROVIDER.upper()}_{sufixo}")

    @property
    def AI_MODEL(self) -> str:
        return self._do_provedor("MODEL")

    @property
    def AI_API_KEY(self) -> str:
        return self._do_provedor("API_KEY")

    @property
    def AI_API_KEYS(self) -> tuple:
        """Todas as chaves do provedor ativo: a principal primeiro, depois as extras (sem repetir)."""
        principal = self.AI_API_KEY
        extras_raw = self._do_provedor("API_KEYS_EXTRA")
        extras = [c.strip() for c in extras_raw.split(",") if c.strip()]
        chaves = [principal] if principal else []
        chaves += [c for c in extras if c not in chaves]
        return tuple(chaves)

    @property
    def IA_DISPONIVEL(self) -> bool:
        return bool(self.ENABLE_LLM and self.AI_API_KEY)

settings = Settings()
