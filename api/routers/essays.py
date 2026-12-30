import json
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session
from typing import List, Dict
import database
import models
import schemas
from services.ai_errors import detectar_erros_com_ia
from services.ai_service import analisar_redacao_completa, get_pontuacao_sugestao, analisar_redacao_completa_por_competencias
from services.concurso_service import analisar_redacao_concurso_dissertativa
from services.discursiva_service import analisar_questao_discursiva
from services.text_service import text_service
from services.storage_service import salvar_foto_redacao
from core.config import settings
from core.sessao import exigir_usuario
from api.routers.analysis import recuo_de_paragrafo, sigla_conhecida

router = APIRouter(prefix="/essays", tags=["essays"])

TIPOS_ACEITOS = {"image/jpeg", "image/png", "image/webp"}
TAMANHO_MAXIMO = 8 * 1024 * 1024


def _eh_dono_ou_admin(essay: models.Essay, usuario: models.User) -> bool:
    return essay.student_id == usuario.id or usuario.email.lower() in settings.ADMIN_EMAILS


def _pontuacao_da_correcao(correction_json: str | None) -> dict | None:
    """Extrai a nota (c1..c5) de dentro de um correction_json, se ele realmente tiver uma
    análise de IA embutida — pra nunca precisar confiar na nota que o cliente mandou solta."""
    if not correction_json:
        return None
    try:
        data = json.loads(correction_json)
    except Exception:
        return None
    return (data.get("ai_competencies_analysis") or {}).get("pontuacao_estimada") or None


def _eh_professor_da_turma(db: Session, usuario: models.User, classroom_id: int) -> bool:
    if usuario.email.lower() in settings.ADMIN_EMAILS:
        return True
    if usuario.role != "teacher":
        return False
    turma = db.query(models.Classroom).filter_by(id=classroom_id, school_id=usuario.school_id).first()
    if not turma:
        return False
    # Turma sem dono registrado (dado antigo): qualquer professor da escola ainda pode mexer.
    return turma.created_by is None or turma.created_by == usuario.id


@router.post("", response_model=schemas.EssayDetailResponse)
async def create_essay(
    essay_in: schemas.EssayCreate,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    student = usuario

    # Nota manual (score_c* vindo do cliente) só é aceita de professor/admin — um aluno comum
    # nunca pode se autoatribuir pontuação; a dele sempre vem da IA calculada aqui no servidor.
    is_privileged = usuario.email.lower() in settings.ADMIN_EMAILS
    is_manual = is_privileged and (essay_in.score_c1 > 0 or essay_in.score_c2 > 0 or essay_in.score_c3 > 0 or essay_in.score_c4 > 0 or essay_in.score_c5 > 0)
    if not is_manual and (not settings.IA_DISPONIVEL):
        raise HTTPException(
            status_code=503,
            detail="A correção por IA está desativada ou não configurada no backend e nenhuma nota manual foi fornecida."
        )
        
    correction_data = None
    if essay_in.correction_json:
        try:
            correction_data = json.loads(essay_in.correction_json)
        except:
            pass
            
    if not correction_data:
        formatted_matches = []
        http_client = text_service.get_client()
        if http_client is not None:
            try:
                response = await http_client.post(
                    f"{settings.LANGUAGETOOL_URL}/v2/check",
                    data={
                        "text": essay_in.text,
                        "language": "pt-BR",
                        "level": "picky",
                        "enabledOnly": "false",
                    }
                )
                if response.status_code == 200:
                    data = response.json()
                    for match in data.get("matches", []):
                        if recuo_de_paragrafo(match, essay_in.text) or sigla_conhecida(match, essay_in.text):
                            continue
                        formatted_match = {
                            "message": match.get("message", ""),
                            "replacements": match.get("replacements", []),
                            "offset": match.get("offset", 0),
                            "length": match.get("length", 0),
                            "ruleId": match.get("rule", {}).get("id", ""),
                            "context": match.get("context", {}),
                        }
                        formatted_matches.append(formatted_match)
            except Exception as e:
                print(f"Erro LanguageTool em /essays: {e}")
                
        if settings.IA_DISPONIVEL:
            try:
                erros_ia = await detectar_erros_com_ia(essay_in.text, formatted_matches)
                formatted_matches.extend(erros_ia)
            except Exception as e:
                print(f"Erro em acentuação: {e}")

        num_erros = len(formatted_matches)
        is_concurso = essay_in.format == "concurso_dissertativa"
        is_discursiva = essay_in.format == "concurso_discursiva"

        ai_analysis = None
        ai_competencies_analysis = None
        ai_criteria_analysis = None
        ai_checklist_analysis = None
        if settings.IA_DISPONIVEL:
            if is_concurso:
                try:
                    ai_criteria_analysis = await analisar_redacao_concurso_dissertativa(
                        essay_in.text, essay_in.theme, formatted_matches
                    )
                except Exception as e:
                    print(f"Erro IA concurso: {e}")
            elif is_discursiva:
                try:
                    ai_checklist_analysis = await analisar_questao_discursiva(
                        essay_in.text, essay_in.theme, essay_in.gabarito, formatted_matches
                    )
                except Exception as e:
                    print(f"Erro IA discursiva: {e}")
            else:
                try:
                    ai_analysis = await analisar_redacao_completa(essay_in.text, formatted_matches, essay_in.theme)
                except Exception as e:
                    print(f"Erro IA antiga: {e}")

                try:
                    ai_competencies_analysis = await analisar_redacao_completa_por_competencias(
                        essay_in.text, essay_in.theme, formatted_matches
                    )
                except Exception as e:
                    print(f"Erro IA competências: {e}")

        llm_punctuation_suggestion = None
        if num_erros == 0 and settings.IA_DISPONIVEL and not is_concurso and not is_discursiva:
            try:
                llm_punctuation_suggestion = await get_pontuacao_sugestao(essay_in.text)
            except Exception as e:
                print(f"Erro pontuação: {e}")

        correction_data = {
            "original_text": essay_in.text,
            "corrections_found": num_erros,
            "matches": formatted_matches,
            "llm_punctuation_suggestion": llm_punctuation_suggestion,
            "ai_analysis": ai_analysis,
            "ai_competencies_analysis": ai_competencies_analysis,
            "ai_criteria_analysis": ai_criteria_analysis,
            "ai_checklist_analysis": ai_checklist_analysis,
            "ai_used": bool(ai_analysis or ai_competencies_analysis or ai_criteria_analysis or ai_checklist_analysis or llm_punctuation_suggestion),
            "ai_ready": num_erros == 0
        }

    is_concurso = essay_in.format == "concurso_dissertativa"
    is_discursiva = essay_in.format == "concurso_discursiva"
    c1, c2, c3, c4, c5 = 0, 0, 0, 0, 0
    score_total = 0
    pontuacao_estimada = None
    nota_generica = None
    if correction_data:
        if is_concurso:
            nota_generica = correction_data.get("ai_criteria_analysis")
        elif is_discursiva:
            nota_generica = correction_data.get("ai_checklist_analysis")
        else:
            if correction_data.get("ai_competencies_analysis"):
                pontuacao_estimada = correction_data["ai_competencies_analysis"].get("pontuacao_estimada")

    if is_concurso or is_discursiva:
        if nota_generica and nota_generica.get("nota_total") is not None:
            # Nota do concurso/discursiva é 0-100: normaliza pra 0-1000 em score_total pra ficar
            # comparável com o ENEM nas listagens; score_c1..c5 não se aplicam a estes formatos.
            score_total = round(nota_generica["nota_total"] / 100 * 1000)
        elif not is_manual:
            raise HTTPException(
                status_code=500,
                detail="A correção por IA falhou e não gerou pontuação para a redação. Verifique a configuração de IA no backend."
            )
    elif pontuacao_estimada:
        # Se a redação foi anulada, a pontuação estimada já estará preenchida com zeros no ai_service
        c1 = pontuacao_estimada.get("c1", 0)
        c2 = pontuacao_estimada.get("c2", 0)
        c3 = pontuacao_estimada.get("c3", 0)
        c4 = pontuacao_estimada.get("c4", 0)
        c5 = pontuacao_estimada.get("c5", 0)
    else:
        # Sem nota da IA e sem notas manuais do professor, levantamos erro para evitar notas mockadas
        if not is_manual:
            raise HTTPException(
                status_code=500,
                detail="A correção por IA falhou e não gerou pontuação para a redação. Verifique a configuração de IA no backend."
            )

    # A nota do cliente só vale quando foi um professor/admin que a mandou (is_manual já
    # exige isso) — senão a nota da IA calculada acima sempre prevalece, mesmo que o
    # aluno tenha enviado um score_c* (o app sempre manda sua própria estimativa local).
    score_c1 = essay_in.score_c1 if (is_manual and essay_in.score_c1 > 0) else c1
    score_c2 = essay_in.score_c2 if (is_manual and essay_in.score_c2 > 0) else c2
    score_c3 = essay_in.score_c3 if (is_manual and essay_in.score_c3 > 0) else c3
    score_c4 = essay_in.score_c4 if (is_manual and essay_in.score_c4 > 0) else c4
    score_c5 = essay_in.score_c5 if (is_manual and essay_in.score_c5 > 0) else c5
    if not is_concurso and not is_discursiva:
        score_total = score_c1 + score_c2 + score_c3 + score_c4 + score_c5

    db_essay = models.Essay(
        student_id=usuario.id,
        activity_id=essay_in.activity_id,
        activity_context=essay_in.activity_context,
        theme=essay_in.theme,
        format=essay_in.format,
        text=essay_in.text,
        score_c1=score_c1,
        score_c2=score_c2,
        score_c3=score_c3,
        score_c4=score_c4,
        score_c5=score_c5,
        score_total=score_total,
        correction_json=json.dumps(correction_data),
        teacher_notes=essay_in.teacher_notes
    )

    student.quota_used += 1
    db.add(db_essay)
    db.commit()
    db.refresh(db_essay)
    return db_essay


@router.post("/{essay_id}/photo", response_model=schemas.EssayDetailResponse)
async def upload_essay_photo(
    essay_id: int,
    image: UploadFile = File(...),
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    """Guarda a foto do caderno que originou esta entrega, pra conferência depois."""
    essay = db.query(models.Essay).filter(models.Essay.id == essay_id).first()
    if not essay:
        raise HTTPException(status_code=404, detail="Redação não encontrada.")
    if not _eh_dono_ou_admin(essay, usuario):
        raise HTTPException(status_code=403, detail="Essa redação não é sua.")
    if image.content_type not in TIPOS_ACEITOS:
        raise HTTPException(status_code=400, detail="Envie uma foto em JPG, PNG ou WEBP.")

    dados = await image.read(TAMANHO_MAXIMO + 1)
    if len(dados) > TAMANHO_MAXIMO:
        raise HTTPException(status_code=413, detail="A foto é grande demais (máximo de 8 MB).")
    if not dados:
        raise HTTPException(status_code=400, detail="A foto chegou vazia.")

    try:
        url = salvar_foto_redacao(dados, image.content_type, essay.student_id)
    except Exception as erro:
        print(f"[AVISO] Falha ao guardar foto da redação {essay_id}: {type(erro).__name__}")
        url = None

    if url:
        essay.photo_url = url
        db.commit()
        db.refresh(essay)
    return essay


@router.get("/student/{student_id}", response_model=List[schemas.EssayResponse])
def list_essays_by_student(
    student_id: int,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    if student_id != usuario.id and usuario.email.lower() not in settings.ADMIN_EMAILS:
        raise HTTPException(status_code=403, detail="Você só pode ver as suas próprias redações.")
    return db.query(models.Essay).filter(models.Essay.student_id == student_id).order_by(models.Essay.created_at.desc()).all()

@router.get("/classroom/{classroom_id}", response_model=List[schemas.EssayResponse])
def list_essays_by_classroom(
    classroom_id: int,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    if not _eh_professor_da_turma(db, usuario, classroom_id):
        raise HTTPException(status_code=403, detail="Você não é professor dessa turma.")
    return db.query(models.Essay).join(models.User, models.Essay.student_id == models.User.id).filter(models.User.classroom_id == classroom_id).order_by(models.Essay.created_at.desc()).all()

@router.get("/{essay_id}", response_model=schemas.EssayDetailResponse)
def get_essay_detail(
    essay_id: int,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    essay = db.query(models.Essay).filter(models.Essay.id == essay_id).first()
    if not essay:
        raise HTTPException(status_code=404, detail="Redação não encontrada.")
    if not _eh_dono_ou_admin(essay, usuario):
        raise HTTPException(status_code=403, detail="Essa redação não é sua.")
    return essay

@router.patch("/{essay_id}/notes", response_model=schemas.EssayDetailResponse)
def update_essay_notes(
    essay_id: int,
    notes_in: schemas.EssayNotesUpdate,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    essay = db.query(models.Essay).filter(models.Essay.id == essay_id).first()
    if not essay:
        raise HTTPException(status_code=404, detail="Redação não encontrada.")
    if not essay.student or not _eh_professor_da_turma(db, usuario, essay.student.classroom_id):
        raise HTTPException(status_code=403, detail="Você não é professor dessa turma.")

    dados = notes_in.model_dump(exclude_unset=True)
    if "teacher_notes" in dados:
        essay.teacher_notes = dados["teacher_notes"] or ""
    if "teacher_marks" in dados:
        essay.teacher_marks = dados["teacher_marks"]
    essay.teacher_feedback_unread = True
    db.commit()
    db.refresh(essay)
    return essay


@router.patch("/{essay_id}/feedback-lido", response_model=schemas.EssayDetailResponse)
def marcar_feedback_como_lido(
    essay_id: int,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    essay = db.query(models.Essay).filter(models.Essay.id == essay_id).first()
    if not essay:
        raise HTTPException(status_code=404, detail="Redação não encontrada.")
    if not _eh_dono_ou_admin(essay, usuario):
        raise HTTPException(status_code=403, detail="Essa redação não é sua.")

    essay.teacher_feedback_unread = False
    db.commit()
    db.refresh(essay)
    return essay


@router.patch("/{essay_id}", response_model=schemas.EssayDetailResponse)
def update_essay_content(
    essay_id: int,
    essay_in: schemas.EssayUpdate,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    """Atualiza a entrega já enviada (ex.: a nota melhora quando a análise por IA termina depois)."""
    essay = db.query(models.Essay).filter(models.Essay.id == essay_id).first()
    if not essay:
        raise HTTPException(status_code=404, detail="Redação não encontrada.")
    if essay.student_id != usuario.id:
        raise HTTPException(status_code=403, detail="Essa redação não é sua.")

    dados = essay_in.model_dump(exclude_unset=True)
    is_privileged = usuario.email.lower() in settings.ADMIN_EMAILS
    if not is_privileged and any(campo.startswith("score_c") for campo in dados):
        # Aluno não manda a própria nota: ela é extraída do correction_json que ele mandou
        # junto (a análise de IA de verdade) — sem isso embutido, a nota enviada é ignorada.
        pontuacao = _pontuacao_da_correcao(dados.get("correction_json") or essay.correction_json)
        for campo in ("score_c1", "score_c2", "score_c3", "score_c4", "score_c5"):
            if campo in dados:
                dados[campo] = pontuacao.get(campo.replace("score_", ""), 0) if pontuacao else getattr(essay, campo)

    for campo, valor in dados.items():
        setattr(essay, campo, valor)
    if any(campo.startswith("score_c") for campo in dados):
        essay.score_total = essay.score_c1 + essay.score_c2 + essay.score_c3 + essay.score_c4 + essay.score_c5

    db.commit()
    db.refresh(essay)
    return essay
