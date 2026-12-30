import json
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON, Boolean, Date
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base

class Redacao(Base):
    __tablename__ = "redacoes"

    id = Column(Integer, primary_key=True, index=True)
    tema = Column(String, nullable=True)
    texto = Column(Text, nullable=False)
    data_criacao = Column(DateTime, default=datetime.utcnow)

    feedbacks = relationship("Feedback", back_populates="redacao", cascade="all, delete-orphan")


class Feedback(Base):
    __tablename__ = "feedbacks"

    id = Column(Integer, primary_key=True, index=True)
    redacao_id = Column(Integer, ForeignKey("redacoes.id", ondelete="CASCADE"), nullable=False)
    dados_correcao = Column(JSON, nullable=False)
    data_criacao = Column(DateTime, default=datetime.utcnow)

    redacao = relationship("Redacao", back_populates="feedbacks")


class School(Base):
    __tablename__ = "schools"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    users = relationship("User", back_populates="school")
    classrooms = relationship("Classroom", back_populates="school", cascade="all, delete-orphan")


class Classroom(Base):
    __tablename__ = "classrooms"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False)
    # Código que o professor compartilha com a turma: o aluno usa pra entrar nela (ver classrooms.join_classroom).
    invite_code = Column(String, unique=True, index=True, nullable=False)
    # Professor que criou a turma: só ele (ou o admin) mexe nela — outro professor da mesma escola não vê/edita.
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    school = relationship("School", back_populates="classrooms")
    users = relationship("User", back_populates="classroom", foreign_keys="User.classroom_id")
    activities = relationship("Activity", back_populates="classroom", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, default="student", nullable=False)
    quota_limit = Column(Integer, default=20, nullable=False)
    quota_used = Column(Integer, default=0, nullable=False)
    school_id = Column(Integer, ForeignKey("schools.id", ondelete="SET NULL"), nullable=True)
    classroom_id = Column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    school = relationship("School", back_populates="users")
    classroom = relationship("Classroom", back_populates="users", foreign_keys=[classroom_id])
    essays = relationship("Essay", back_populates="student", cascade="all, delete-orphan")


class UsoDiario(Base):
    """Quantos pedidos de IA cada conta fez no dia."""
    __tablename__ = "uso_diario"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    dia = Column(Date, primary_key=True)
    pedidos = Column(Integer, default=0, nullable=False)


class CorrecaoUsada(Base):
    """Quantas correções com nota cada conta já usou da cota grátis."""
    __tablename__ = "correcoes_usadas"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    usadas = Column(Integer, default=0, nullable=False)


class UsoTokensIA(Base):
    """Quantos tokens de entrada/saída cada modelo de IA gastou, somado por dia."""
    __tablename__ = "uso_tokens_ia"

    provider = Column(String, primary_key=True)
    model = Column(String, primary_key=True)
    dia = Column(Date, primary_key=True)
    tokens_entrada = Column(Integer, default=0, nullable=False)
    tokens_saida = Column(Integer, default=0, nullable=False)
    chamadas = Column(Integer, default=0, nullable=False)


class Activity(Base):
    __tablename__ = "activities"

    id = Column(Integer, primary_key=True, index=True)
    theme = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    due_date = Column(DateTime, nullable=True)
    classroom_id = Column(Integer, ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    classroom = relationship("Classroom", back_populates="activities")
    creator = relationship("User")
    essays = relationship("Essay", back_populates="activity", cascade="all, delete-orphan")

    @property
    def classroom_name(self):
        return self.classroom.name if self.classroom else None

    @property
    def school_name(self):
        return self.classroom.school.name if self.classroom and self.classroom.school else None


class Essay(Base):
    __tablename__ = "essays"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    activity_id = Column(Integer, ForeignKey("activities.id", ondelete="SET NULL"), nullable=True)
    theme = Column(String, nullable=False)
    # "enem" (padrão) ou "concurso_dissertativa": muda só a régua de correção (prompt de IA e o
    # que vai em correction_json) — score_c1..c5 seguem existindo só pra redação do ENEM.
    format = Column(String, default="enem", nullable=False, server_default="enem")
    text = Column(Text, nullable=False)
    score_c1 = Column(Integer, default=0, nullable=False)
    score_c2 = Column(Integer, default=0, nullable=False)
    score_c3 = Column(Integer, default=0, nullable=False)
    score_c4 = Column(Integer, default=0, nullable=False)
    score_c5 = Column(Integer, default=0, nullable=False)
    score_total = Column(Integer, default=0, nullable=False)
    correction_json = Column(Text, nullable=True)
    teacher_notes = Column(Text, nullable=True)
    # Lista JSON de {id, trecho, comentario}: trechos específicos que o professor marcou no texto.
    teacher_marks = Column(Text, nullable=True)
    # Liga quando o professor salva nota/marcação; o aluno desliga ao abrir a redação (sininho).
    teacher_feedback_unread = Column(Boolean, default=False, nullable=False)
    photo_url = Column(String, nullable=True)
    # Escola/turma/turno vindos do link da atividade (hoje só na URL, sem tabela própria ainda).
    activity_context = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    student = relationship("User", back_populates="essays")
    activity = relationship("Activity", back_populates="essays")

    @property
    def student_name(self):
        return self.student.name if self.student else None

    @property
    def ai_pendente(self):
        """True enquanto só a passagem rápida (LanguageTool) rodou: a nota ainda vai mudar
        quando a análise de IA terminar (ou pode nunca terminar, se ela falhar)."""
        if not self.correction_json:
            return False
        try:
            dados = json.loads(self.correction_json)
        except (TypeError, ValueError):
            return False
        return not bool(dados.get("ai_analysis"))


class Theme(Base):
    __tablename__ = "themes"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, unique=True, index=True, nullable=False)
    source = Column(String, nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

