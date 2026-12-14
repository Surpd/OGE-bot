import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode, RefObject } from "react";
import { Tabs } from "@base-ui/react/tabs";
import { MathText } from "../MathText";
import { MatchingAnswer, NumberAnswer, answerReady } from "./answer-input";
import { Coach, CoachFeedback } from "./bop-live/Coach";
import { outcome, summary, type Cue } from "./bop-live/voice";
import { examExpansionNote, examMissingNote, examOutcomeLabel, examTypeEvidence, examTypeLabel, examTypeNext, type ExamChange, type ExamFocus, type ExamOutcome, type ExamProgress, type ExamType } from "./exam-progress";
import { progressHash } from "./practice-model";
import { ArrowLeft, ArrowRight, BookOpen, Check, ChevronRight, Lightbulb, SkipForward } from "./icons";
import { MaterialImage } from "./material-viewer";
import type { MaterialLoader } from "./material-viewer";
import "./learning.css";
import "./session-visual.css";
import "./solve-visual.css";

type ServerMaterial = { kind: "image"; id: string; title: string; url: string };
type SkillState = { stage: string; practice: number };
type SkillResult = {
  family_id: string;
  title: string;
  target: number;
  steps: { before: SkillState; after: SkillState; reason?: string | null }[];
  with_hint: number;
  without_hint: number;
  retried: number;
  independent?: number;
};

export type ServerSolveItem = {
  id: string;
  number: number;
  family_id: string;
  title: string;
  prompt: string;
  display_prompt?: string;
  answer_options?: { value: string; text?: string; image?: string }[];
  multiple?: boolean;
  number_title?: string;
  exam_reason?: string;
  exam_outcome?: ExamOutcome;
  context?: string;
  materials: ServerMaterial[];
  instruction: string;
  input: "numeric" | "choice" | "code" | "matching" | "written";
  allowed_digits?: string;
  code_min_length?: number;
  code_max_length?: number;
  code_unique?: boolean;
  code_ignore_spaces?: boolean;
  allow_minus?: boolean;
  allow_decimal?: boolean;
  letters?: string[];
  choices?: string[];
  attempts: number;
  hints_used: number;
  milestone?: string | null;
  previous_independent?: boolean;
  has_hint?: boolean;
  hint?: string;
  display_hint?: string;
  outcome: "issued" | "solved" | "failed" | "skipped" | "solution_viewed" | "submitted";
  draft: string;
  draft_revision?: number;
  feedback?: { answer?: string; display_answer?: string; solution?: string[]; display_solution?: string[]; correct?: boolean; explanation?: string } | null;
  written?: {
    allow_photo: boolean;
    allow_text?: boolean;
    score?: number | null;
    max_score: number;
    status?: string | null;
    revision?: number;
    notice?: string | null;
    explanation?: string;
    bot_url?: string;
    bot_command?: string;
  };
};
export type ServerSolveSession = {
  id: string;
  mode: string;
  status: "active" | "completed" | "abandoned";
  position: number;
  count: number;
  item?: ServerSolveItem | null;
  story?: { id: string; title: string } | null;
  result?: {
    correct: number;
    total: number;
    independent: number;
    xp: number;
    xp_pending?: boolean;
    xp_reasons?: ("mode" | "daily_limit" | "repeat" | "no_solution")[];
    game_pending?: boolean;
    award_ids?: string[];
    exam_score?: number;
    exam_max?: number;
    written_score?: number | null;
    written_max?: number;
    learning_changes?: { family_id: string; title: string; before: string; after: string; practice: number }[];
    learning_details?: SkillResult[];
    exam_changes?: ExamChange[];
    exam_outcomes?: ExamOutcome[];
    exam_next?: ExamFocus | null;
  } | null;
};

export type ServerSolveAction = {
  type: "answer" | "next" | "hint" | "skip" | "solution" | "draft" | "photo";
  itemId: string;
  answer?: string;
  attempt?: number;
  revision?: number;
  file?: File;
};

type ServerSolveProps = {
  session: ServerSolveSession;
  onAction: (action: ServerSolveAction) => Promise<void>;
  loadMaterial: MaterialLoader;
  refresh?: () => Promise<void>;
  awardActions?: ReactNode[];
  examProgress?: ExamProgress;
  examProgressCurrent?: boolean;
  onNextFocus?: (focus: ExamFocus) => void;
  busy?: boolean;
  backHandler: RefObject<(() => void) | null>;
  exit: () => void;
};

function RemoteStory({
  context,
  materials,
  loadMaterial,
  storageKey,
}: {
  context: string;
  materials: ServerMaterial[];
  loadMaterial: MaterialLoader;
  storageKey?: string;
}) {
  const [preferred, setPreferred] = useState(() => {
    try {
      return storageKey ? sessionStorage.getItem(storageKey) : null;
    } catch {
      return null;
    }
  });
  const selected = materials.find((material) => material.title === preferred)?.id ?? "description";
  function select(value: string) {
    const title = materials.find((material) => material.id === value)?.title ?? "";
    setPreferred(title);
    if (!storageKey) return;
    try {
      sessionStorage.setItem(storageKey, title);
    } catch {
      // The selected material still stays available on this screen.
    }
  }
  return (
    <Tabs.Root value={selected} onValueChange={(value) => select(String(value))} className="ln-story-block">
      <Tabs.List className="ln-material-tabs" aria-label="Общие материалы">
        <Tabs.Tab value="description">Описание</Tabs.Tab>
        {materials.map((material) => <Tabs.Tab value={material.id} key={material.id}>{material.title}</Tabs.Tab>)}
      </Tabs.List>
      <Tabs.Panel value="description" className="ln-material-text"><MathText text={context} /></Tabs.Panel>
      {materials.map((material) => (
        <Tabs.Panel value={material.id} key={material.id}>
          <MaterialImage src={material.url} label={material.title} load={loadMaterial} />
        </Tabs.Panel>
      ))}
    </Tabs.Root>
  );
}

function PhotoInput({
  file,
  disabled,
  onChange,
}: {
  file: File | null;
  disabled: boolean;
  onChange: (file: File | null) => void;
}) {
  const [preview, setPreview] = useState<{ file: File; url: string }>();
  const [previewError, setPreviewError] = useState<File>();
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreview({ file, url });
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return (
    <div className="ln-photo-input">
      <h2>Фото решения</h2>
      {file && preview?.file === file && previewError !== file && (
        <img src={preview.url} alt="Предпросмотр фотографии решения" onError={() => setPreviewError(file)} />
      )}
      {file && previewError === file && <p className="ln-feedback" role="status">Предпросмотр снимка недоступен.</p>}
      <label className="ln-secondary ln-photo-label">
        {file ? "Заменить фотографию" : "Выбрать фотографию"}
        <input type="file" accept="image/*" disabled={disabled} onChange={(event) => {
          const selected = event.target.files?.[0];
          if (selected) onChange(selected);
          event.target.value = "";
        }} />
      </label>
      <label className="ln-secondary ln-photo-label">
        Сделать снимок
        <input type="file" accept="image/*" capture="environment" disabled={disabled} onChange={(event) => {
          const selected = event.target.files?.[0];
          if (selected) onChange(selected);
          event.target.value = "";
        }} />
      </label>
      {file && <button className="ln-text-button" type="button" disabled={disabled} onClick={() => onChange(null)}>Удалить фотографию</button>}
    </div>
  );
}

function ServerQuestion({ session, item, onAction, loadMaterial, refresh, exit, backHandler, examProgress }: ServerSolveProps & { item: ServerSolveItem }) {
  const [edit, setEdit] = useState({ value: item.draft, attempt: item.attempts });
  const draft = edit.attempt === item.attempts ? edit.value : item.draft;
  const leaving = useRef(false);
  const setDraft = (value: string) => {
    if (!leaving.current) setEdit({ value, attempt: item.attempts });
  };
  const [pending, setPending] = useState<ServerSolveAction["type"]>();
  const [error, setError] = useState("");
  const [confirmSolution, setConfirmSolution] = useState(false);
  const [photo, setPhoto] = useState<File | null>(null);
  const [draftError, setDraftError] = useState(false);
  const inFlight = useRef(false);
  const transport = useRef(onAction);
  const saving = useRef<{ value: string; promise: Promise<void> } | null>(null);
  function save(value: string) {
    if (saving.current?.value === value) return saving.current.promise;
    const request = transport.current({ type: "draft", itemId: item.id, answer: value });
    saving.current = { value, promise: request };
    void request.finally(() => {
      if (saving.current?.promise === request) saving.current = null;
    }).catch(() => {});
    return request;
  }
  const answerForm = useRef<HTMLFormElement>(null);
  function focusAnswer() {
    const form = answerForm.current;
    const target = form?.querySelector<HTMLElement>("input:checked")
      ?? form?.querySelector<HTMLElement>("#next-answer, select, textarea, input");
    target?.focus({ preventScroll: true });
  }
  const heading = useRef<HTMLHeadingElement>(null);
  const action = useRef<HTMLButtonElement>(null);
  const terminal = item.outcome !== "issued";
  const exam = session.mode === "exam";
  const scored = exam || session.mode === "challenge";
  const written = item.input === "written";
  const canWrite = Boolean(item.written?.allow_text);
  const allowPhoto = Boolean(item.written?.allow_photo);
  const writtenScore = item.written?.score;
  const hasGrade = typeof writtenScore === "number";
  const waitingForGrade = item.written?.status === "pending";
  const canAnswer = !terminal && !waitingForGrade;
  const canSubmit = canAnswer && (!written || allowPhoto || canWrite);
  const advancing = terminal || (hasGrade && !photo);
  const itemId = item.id;
  const choices = item.answer_options ?? (item.choices ?? [...(item.allowed_digits ?? "")]).map(
    (text, index) => ({ value: String(index + 1), text, image: undefined }),
  );
  const usesOptions = item.input === "choice" || Boolean(item.multiple && item.answer_options);
  const usesGraphs = choices.some((choice) => Boolean(choice.image));
  const solution = item.feedback?.display_solution ?? item.feedback?.solution;
  const [submitted, setSubmitted] = useState<{ value: string; attempt: number }>();
  const lastAnswer = submitted?.attempt === item.attempts ? submitted.value : "";
  const revealCorrect = item.feedback?.answer && usesOptions;
  const showOptions = usesOptions && (canAnswer || revealCorrect);
  const code = item.input === "code" || item.input === "matching";
  const policy = {
    instruction: item.instruction === "Введите ответ." ? "" : item.instruction,
    digits: item.allowed_digits,
    minus: item.allow_minus ?? !code,
    decimal: item.allow_decimal ?? !code,
  };

  const photoError = photo && (photo.size === 0
    ? "Этот снимок пуст. Выбери другую фотографию."
    : photo.size > 4_000_000
      ? "Снимок слишком большой. Прикрепи фотографию меньшего размера."
      : "");
  const ready = canSubmit && (photo
    ? allowPhoto && !photoError
    : item.input === "written"
      ? canWrite && Boolean(draft.trim()) && !draft.includes("\0")
      : answerReady(item.input, draft, policy, {
        count: item.letters?.length,
        choices: usesOptions ? choices.map(({ value }) => value) : undefined,
        multiple: item.multiple,
        minLength: item.code_min_length,
        maxLength: item.code_max_length,
        unique: item.code_unique,
        ignoreSpaces: item.code_ignore_spaces,
      }));

  useEffect(() => { transport.current = onAction; }, [onAction]);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, []);
  useEffect(() => {
    if (item.attempts && !terminal && !scored) focusAnswer();
  }, [scored, item.attempts, terminal]);
  useEffect(() => {
    if (terminal && !pending) action.current?.focus({ preventScroll: true });
  }, [terminal, pending]);
  useEffect(() => {
    if (terminal || pending || (draft === item.draft && !saving.current)) return;
    const timeout = window.setTimeout(() => {
      void save(draft).then(
        () => setDraftError(false),
        () => setDraftError(true),
      );
    }, 350);
    return () => window.clearTimeout(timeout);
  }, [terminal, draft, item.draft, itemId, pending]);

  async function send(type: ServerSolveAction["type"], options: Pick<ServerSolveAction, "answer" | "attempt" | "file" | "revision"> = {}) {
    if (inFlight.current) return;
    inFlight.current = true;
    setError("");
    setPending(type);
    try {
      await onAction({ type, itemId, ...options });
      if (type === "photo") setPhoto(null);
    } catch (reason) {
      if (reason instanceof Error && reason.message === "invalid_answer_format") {
        setError(item.instruction || "Проверь формат ответа.");
        focusAnswer();
      } else if (type === "photo") {
        const code = reason instanceof Error ? reason.message : "";
        setError(code === "invalid_written_photo"
          ? "Этот снимок не открылся. Выбери другую фотографию."
          : code === "written_photo_too_large"
            ? "Снимок слишком большой. Прикрепи фотографию меньшего размера."
            : "Не удалось отправить снимок. Попробуй ещё раз.");
      } else {
        setError("Не удалось выполнить действие. Попробуй ещё раз.");
      }
    } finally {
      inFlight.current = false;
      setPending(undefined);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || inFlight.current) return;
    if (photo) void send("photo", { file: photo, revision: item.written?.revision });
    else {
      setSubmitted({ value: draft, attempt: item.attempts + 1 });
      void send("answer", { answer: draft, attempt: item.attempts });
    }
  }

  async function leave() {
    if (inFlight.current) return;
    if (canAnswer && (draft !== item.draft || saving.current)) {
      leaving.current = true;
      inFlight.current = true;
      setPending("draft");
      try {
        await save(draft);
      } catch {
        setDraftError(true);
        return;
      } finally {
        leaving.current = false;
        inFlight.current = false;
        setPending(undefined);
      }
    }
    exit();
  }
  useLayoutEffect(() => {
    backHandler.current = () => void leave();
    return () => { backHandler.current = null; };
  });

  const coach = !scored && !written;
  const retry = coach && !terminal && item.attempts === 1;
  const offerHelp = retry && !item.hint && (item.has_hint ?? true);
  const sceneId = session.id + ":" + item.id;
  const hintButton = <button type="button" className="ln-text-button"
    disabled={Boolean(pending) || !(item.has_hint ?? !item.hint)} onClick={() => void send("hint")}>
    <Lightbulb size={17} /> Подсказка
  </button>;

  return (
    <section className="ln-screen ln-solve ln-server-solve" data-number={item.number}>
      <div className="ln-solve-nav">
        <button type="button" className="ln-icon ln-solve-back" aria-label="Выйти из занятия" onClick={() => void leave()}><ArrowLeft size={22} /></button>
        <div className="ln-solve-progress">
          <div><strong>{exam ? "Пробник" : session.mode === "challenge" ? "Вызов дня" : "Тренировка"}</strong><span>{session.position} из {session.count}</span></div>
          <div
            className="ln-progress"
            role="progressbar"
            aria-label="Прогресс занятия"
            aria-valuenow={session.position - Number(!terminal)}
            aria-valuemax={session.count}
          >
            <div><div style={{ width: `${100 * (session.position - Number(!terminal)) / session.count}%` }} /></div>
          </div>
        </div>
      </div>
      <article className="ln-problem">
        <div className="ln-problem-head">
          <span className="ln-badge">№{item.number}</span>
          <h1 ref={heading} tabIndex={-1}>{examProgress && item.number <= 19 ? item.title : item.number_title ?? item.title}</h1>
        </div>
        {item.exam_reason && <p className="ln-exam-task-reason">{item.exam_reason}</p>}
        <div className="ln-prompt ln-remote-prompt"><MathText text={item.display_prompt ?? item.prompt} /></div>
        {!item.context && (!usesGraphs || !showOptions) && (usesGraphs ? item.materials.slice(0, 1) : item.materials).map((material) => <MaterialImage key={material.id} src={material.url} label={material.title} load={loadMaterial} />)}
      </article>
      {session.story && item.number <= 5 && (
        <div className="ln-story-heading">
          <h2>{session.story.title}</h2>
          {(session.mode === "scenario" || session.mode === "exam") && (
            <span>Задание {item.number} из 5</span>
          )}
        </div>
      )}
      {item.context && <RemoteStory
        context={item.context}
        materials={item.materials}
        loadMaterial={loadMaterial}
        storageKey={session.story ? `bop-material:${session.id}:${session.story.id}` : undefined}
      />}
      {coach && !terminal && item.hint && (
        <CoachFeedback number={item.number} identity={sceneId + ":" + item.hints_used} cue="hint"
          detail={<>{retry && <b>Подсказка. </b>}<MathText text={item.display_hint ?? item.hint} /></>}>
          <Lightbulb size={17} /> {retry ? "Неверно · Ещё 1 попытка" : "Подсказка"}
        </CoachFeedback>
      )}
      {!coach && item.hint && <div className="ln-note ln-hint"><strong>Подсказка</strong><p><MathText text={item.display_hint ?? item.hint} /></p></div>}
      {retry && !item.hint && (
        <CoachFeedback number={item.number} identity={sceneId} cue="difficulty" action={offerHelp && hintButton}>
          Пока неверно. Осталась одна попытка.
        </CoachFeedback>
      )}
      {coach && terminal && (item.outcome === "solved" || item.outcome === "failed") ? (
        <CoachFeedback number={item.number} identity={sceneId}
          cue={item.exam_outcome ? examBeat(item.exam_outcome) : outcome(item.outcome === "solved", item.attempts, item.hints_used > 0)}
          detail={!examProgress && !item.exam_outcome && item.milestone === "gap_closed" ? "Пробел закрыт"
            : !examProgress && !item.exam_outcome && item.milestone === "skill_confirmed" ? "Навык закреплён" : undefined}>
          {item.outcome === "solved" ? <><Check size={18} /> {item.hints_used && !item.exam_outcome ? "Верно с подсказкой" : "Верно"}</> : "Попытки закончились"}
        </CoachFeedback>
      ) : terminal && (
        <div className="ln-solve-reaction">
          <p className={item.outcome === "failed" ? "ln-verdict ln-wrong" : "ln-verdict ln-correct"} role="status">
            {item.outcome === "submitted" ? "Ответ сохранён" : item.outcome === "solved" ? "Верно" : item.outcome === "failed" ? "Попытки закончились" : item.outcome === "solution_viewed" ? "Открыт разбор" : "Пропущено"}
          </p>
        </div>
      )}
      {(terminal || retry) && item.exam_outcome && <p className="ln-exam-task-reason">{item.exam_outcome.text}</p>}
      {item.feedback?.answer && !revealCorrect && <p className="ln-note">Ответ <MathText text={item.feedback.display_answer ?? item.feedback.answer} /></p>}
      {hasGrade && (
        <div className="ln-note ln-written-grade" role="status">
          <strong>{writtenScore} из {item.written?.max_score} баллов</strong>
          {(item.feedback?.explanation || item.written?.explanation) && (
            <p><MathText text={item.feedback?.explanation || item.written?.explanation || ""} /></p>
          )}
        </div>
      )}
      {written && !allowPhoto && !terminal && !waitingForGrade && (
        <div className="ln-note">
          <p>{item.written?.notice && /\s/.test(item.written.notice) ? item.written.notice : "Проверка по фотографии сейчас недоступна."}</p>
          {item.written?.bot_url && <a className="ln-text-button" href={item.written.bot_url}>Открыть бота <ArrowRight size={17} /></a>}
          {item.written?.bot_command && <p>Команда <code>{item.written.bot_command}</code></p>}
        </div>
      )}
      {waitingForGrade && (
        <div className="ln-note ln-written-pending" role="status">
          <p>Письменное решение проверяется.</p>
          {refresh && <button className="ln-secondary" type="button" onClick={() => void refresh().catch(() => setError("Не удалось обновить состояние проверки."))}>Обновить статус</button>}
        </div>
      )}
      {written && item.written?.status === "error" && (
        <p className="ln-feedback" role="status">Не удалось проверить снимок. Попробуй загрузить его снова.</p>
      )}
      {(canAnswer || showOptions) && (
        <form ref={answerForm} className="ln-answer" id="next-server-answer" onSubmit={submit}>
          {usesOptions ? (
            <fieldset className="ln-options ln-server-options" data-graphs={usesGraphs || undefined}>
              <legend>{revealCorrect ? "Ответ" : item.multiple ? "Выбери утверждения" : "Выбери вариант ответа"}</legend>
              {usesGraphs && item.materials[0] && (
                <MaterialImage src={item.materials[0].url} label="Варианты ответа на числовой прямой" load={loadMaterial} previewAction="Увеличить графики" />
              )}
              {choices.map(({ value, text, image }) => {
                const checked = draft.includes(value);
                const correct = revealCorrect && item.feedback?.answer?.includes(value);
                const missed = !correct && lastAnswer.includes(value) && item.feedback?.correct === false;
                return (
                  <div className="ln-choice" key={value} data-checked={checked || undefined} data-correct={correct || undefined} data-missed={missed || undefined}>
                    <label className="ln-choice-label">
                      <input
                        type={item.multiple ? "checkbox" : "radio"}
                        name="next-server-choice"
                        value={value}
                        checked={Boolean(correct || checked)}
                        disabled={!canAnswer || Boolean(pending)}
                        onChange={(event) => {
                          const next = event.target.checked
                            ? choices.map((choice) => choice.value).filter((option) => option === value || draft.includes(option)).join("")
                            : draft.replace(value, "");
                          setDraft(item.multiple ? next : value);
                        }}
                        aria-label={image ? "График " + value : undefined}
                      />
                      <span className="ln-choice-index" aria-hidden={Boolean(text || image)}>{value}</span>
                      {text && <span className="ln-choice-text"><MathText text={text} /></span>}
                      {correct && <span className="ln-choice-verdict">Верный вариант</span>}
                      {missed && <span className="ln-choice-verdict">Неверный выбор</span>}
                    </label>
                    {image && <MaterialImage src={image} label="" load={loadMaterial} inline />}
                  </div>
                );
              })}
            </fieldset>
          ) : item.input === "matching" ? (
            <MatchingAnswer policy={policy} letters={item.letters} options={item.allowed_digits?.split("")} value={draft} onChange={setDraft} />
          ) : !written ? (
            <NumberAnswer policy={policy} value={draft} onChange={setDraft} />
          ) : (
            <>
              <label className="ln-field-label" htmlFor="next-server-field">{canWrite ? "Твоё решение" : "Твои записи"}</label>
              <textarea className="ln-answer-input" id="next-server-field" maxLength={6000} rows={5} value={draft} onChange={(event) => setDraft(event.target.value)} />
              {!canWrite && <p className="ln-format">Текст остаётся в черновике.{allowPhoto ? " Для оценки приложи фотографию." : ""}</p>}
              {allowPhoto && <PhotoInput file={photo} disabled={Boolean(pending)} onChange={(file) => {
                setError("");
                setPhoto(file);
              }} />}
            </>
          )}

        </form>
      )}
      {solution?.length ? (
        <div className="ln-note ln-solution"><strong>{written ? "Эталонный разбор" : "Разбор"}</strong><ol>{solution.map((step, index) => <li key={index}><MathText text={step} /></li>)}</ol></div>
      ) : null}
      {(photoError || error) && <p className="ln-feedback" role="alert">{photoError || error}</p>}
      {draftError && <p className="ln-feedback" role="status">Черновик пока не сохранился.</p>}
      {!terminal && !waitingForGrade && (
        <div className="ln-help-actions">
          {!scored && !offerHelp && hintButton}
          {!scored && <button type="button" className="ln-text-button" disabled={Boolean(pending)} aria-expanded={confirmSolution} onClick={() => setConfirmSolution(!confirmSolution)}><BookOpen size={17} /> Разбор</button>}
          <button type="button" className="ln-text-button" disabled={Boolean(pending)} onClick={() => void send("skip")}><SkipForward size={17} /> Пропустить</button>
        </div>
      )}
      {confirmSolution && !terminal && (
        <div className="ln-note">
          <p>После просмотра разбора задание завершится.</p>
          <button type="button" className="ln-secondary" disabled={Boolean(pending)} onClick={() => void send("solution")}>Открыть разбор</button>
        </div>
      )}
      {!waitingForGrade && (terminal || canSubmit || hasGrade) && (
        <div className="ln-solve-dock">
          <button
            ref={action}
            type={advancing ? "button" : "submit"}
            form={advancing ? undefined : "next-server-answer"}
            className="ln-primary"
            aria-busy={Boolean(pending)}
            disabled={Boolean(pending) || (!advancing && !ready)}
            onClick={advancing ? () => void send("next") : undefined}
          >
            {pending === "photo" ? "Проверяем решение…" : pending ? "Подожди…" : advancing ? session.position >= session.count ? "К результату" : "Следующее задание" : written ? "Отправить на проверку" : scored ? "Сохранить ответ" : "Проверить"}
            {advancing ? <ArrowRight size={19} aria-hidden="true" /> : <Check size={19} aria-hidden="true" />}
          </button>
        </div>
      )}
    </section>
  );
}

const stageLabel: Record<string, string> = {
  unchecked: "Нет данных",
  check: "Нужно проверить",
  gap: "Нужно потренировать",
  practice: "Закрепляется",
  confirmed: "Закреплено",
  reopened: "Нужно потренировать снова",
};

const skillPlural = new Intl.PluralRules("ru-RU");

function SkillSeries({ path, target }: { path: number[]; target: number }) {
  const count = Math.min(path.at(-1) ?? 0, target);
  const retained = Math.min(...path, target);
  let interruptedAt = 0;
  let lastLost = 0;
  let restored = false;
  for (let index = 1; index < path.length; index++) {
    if (path[index] < path[index - 1]) {
      lastLost = path[index - 1];
      interruptedAt = Math.max(interruptedAt, lastLost);
    } else if (interruptedAt > 0 && path[index] >= interruptedAt) {
      restored = true;
      interruptedAt = 0;
    }
  }
  const interruption = interruptedAt > 0
    ? restored ? "Серия восстановилась, затем снова прервалась" : "Серия прервана"
    : restored ? "Серия прервана и восстановлена" : null;

  return (
    <div className="ln-skill-series">
      <div className="ln-skill-series-value">
        <span className="ln-skill-series-track" aria-hidden="true">
          {Array.from({ length: target }, (_, index) =>
            <i key={index} data-fill={index < retained ? "previous" : index < count ? "current" : "empty"} />)}
        </span>
        <span>Серия {count} из {target}</span>
      </div>
      <small>В начале {Math.min(path[0], target)} → в конце {count}</small>
      {interruption && <small>{interruption} · до сброса {Math.min(lastLost, target)} из {target}</small>}
    </div>
  );
}

function SkillProgress({ skill }: { skill: SkillResult }) {
  const stages: string[][] = [];
  const sequences: number[][] = [];
  for (const { before, after } of skill.steps) {
    if (before.stage !== after.stage) {
      const last = stages.at(-1);
      if (last?.at(-1) === before.stage) last.push(after.stage);
      else stages.push([before.stage, after.stage]);
    }
    if (before.practice !== after.practice) {
      const last = sequences.at(-1);
      if (last?.at(-1) === before.practice) last.push(after.practice);
      else sequences.push([before.practice, after.practice]);
    }
  }
  const reasons = new Set(skill.steps.map((step) => step.reason));
  const notes = [
    reasons.has("gap_closed") ? "Прежняя ошибка исправлена, навык закреплён" : reasons.has("skill_confirmed") && "Навык закреплён",
    reasons.has("independent_review") && "Снова получилось после перерыва",
  ].filter(Boolean);
  return (
    <li>
      <strong>{skill.title}</strong>
      {stages.map((path, index) => <span key={index}>{path.map((stage) => stageLabel[stage] ?? stageLabel.unchecked).join(" → ")}</span>)}
      {notes.length > 0 && <span>{notes.join(" · ")}</span>}
      {sequences.map((path, index) => (
        <SkillSeries key={index} path={path} target={skill.target} />
      ))}
      {skill.independent != null && skill.independent > 0 && <small>Самостоятельно — {skill.independent}</small>}
      {skill.with_hint > 0 && <small>Решено с подсказкой — {skill.with_hint}</small>}
      {skill.retried > 0 && <small>Решено со второй попытки — {skill.retried} · в серию не входит</small>}
    </li>
  );
}

function examBeat(outcome: ExamOutcome): Cue {
  if (!outcome.solved) return "review";
  if (outcome.reason === "corrected") return "repair";
  if (outcome.reason === "helped") return "assisted";
  return outcome.credited ? "correct" : "repeat";
}

function ExamResultWork({ outcomes, changes, next, nextState, onNext, busy }: {
  outcomes: ExamOutcome[];
  changes: ExamChange[];
  next?: ExamFocus | null;
  nextState?: ExamType;
  onNext?: (focus: ExamFocus) => void;
  busy?: boolean;
}) {
  const credited = outcomes.filter((entry) => entry.credited).length;
  const confirmed = changes.filter(({ before, after }) => before.stage !== "confirmed" && after.stage === "confirmed").length;
  const focusNumber = next?.number ?? changes[0]?.number ?? outcomes[0]?.number;
  const grouped = new Map<string, number>();
  for (const outcome of outcomes) {
    const label = examOutcomeLabel(outcome);
    grouped.set(label, (grouped.get(label) ?? 0) + 1);
  }
  const mainOutcome = outcomes.find(({ credited: counted }) => !counted) ?? outcomes[0];
  const remaining = changes.filter(({ after }) => after.practice > 0 && after.stage !== "confirmed");
  const evidence = remaining.find(({ type_id }) => type_id === mainOutcome?.type_id && type_id) ?? remaining[0];
  const evidenceMatchesNext = evidence && next?.type_id && evidence.type_id === next.type_id;
  const nextEvidence = nextState ?? (evidenceMatchesNext ? evidence?.after : undefined);
  const showSavedEvidence = evidence && (!evidenceMatchesNext ||
    evidence.after.practice !== nextEvidence?.practice || evidence.after.target !== nextEvidence?.target);
  const singleType = outcomes.length > 0 && outcomes.every(({ type_id }) => type_id === outcomes[0].type_id);
  const ownTitle = singleType && !evidence && outcomes[0].type_id !== next?.type_id ? outcomes[0].title : null;
  return <>
    <section className="ln-exam-work" aria-labelledby="ln-exam-work-title">
      <h2 id="ln-exam-work-title">Как засчиталась работа</h2>
      <p>{ownTitle && <><strong>{ownTitle}</strong> · </>}В зачёт — {credited}{confirmed > 0 && ` · закреплено типов — ${confirmed}`}</p>
      {grouped.size > 0 && <p>{[...grouped].map(([label, count]) => `${label} — ${count}`).join(" · ")}</p>}
      {outcomes.length === 1 && mainOutcome && !mainOutcome.credited && <p>{mainOutcome.text}</p>}
      {showSavedEvidence && <p>
        <strong>{evidence.title}</strong> · После занятия · {examTypeEvidence(evidence.after)}
      </p>}
    </section>
    {next && onNext && next.focus.length > 0 && <div className="ln-exam-next">
      <strong>Дальше · №{next.number} · {next.title}</strong>
      {nextEvidence && nextEvidence.stage !== "unchecked" && <p>Сейчас · {examTypeEvidence(nextEvidence)}</p>}
      {nextEvidence?.expanded && <p>{examExpansionNote}</p>}
      {next.next && <p>{next.next}</p>}
      <button className="ln-primary ln-result-exit" type="button" disabled={busy} onClick={() => onNext(next)}>
        Следующая задача <ArrowRight size={18} aria-hidden="true" />
      </button>
    </div>}
    <div className="ln-exam-links">
      <a className="ln-text-button" href={progressHash(focusNumber)}>
        {focusNumber ? `Прогресс по №${focusNumber}` : "Учебный прогресс"} <ArrowRight size={16} aria-hidden="true" />
      </a>
      <a className="ln-text-button" href={progressHash(undefined, "journal")}>
        История заданий <ArrowRight size={16} aria-hidden="true" />
      </a>
    </div>
    {outcomes.length > 1 && <details className="ln-server-result-details">
      <summary><ChevronRight size={17} aria-hidden="true" /> Задания и зачёт</summary>
      <ol className="ln-exam-outcomes">
        {outcomes.map((entry, index) => <li key={entry.task ?? index}>
          <div><strong>№{entry.number} · {entry.title}</strong></div>
          <p>{entry.text}</p>
        </li>)}
      </ol>
    </details>}
  </>;
}

export function ServerSolve(props: ServerSolveProps) {
  const { session, exit, awardActions = [], examProgress, examProgressCurrent = true, onNextFocus, busy } = props;
  if (session.status === "active" && session.item) {
    return <ServerQuestion {...props} item={session.item} key={session.item.id} />;
  }
  const result = session.result;
  const score = result?.exam_score ?? result?.written_score;
  const hasWrittenResult = session.mode === "written" || result?.written_max !== undefined;
  const scoredResult = session.mode === "exam" || hasWrittenResult;
  const scoreMaximum = scoredResult ? result?.exam_max ?? result?.written_max : result?.total;
  const examOutcomes = result?.exam_outcomes;
  const legacyMasteryResult = !!examProgress && !examOutcomes && result?.exam_changes === undefined && !scoredResult;
  const savedNext = result?.exam_next;
  const currentFocus = examProgressCurrent && savedNext ? examProgress?.types[savedNext.type_id] : undefined;
  const next = !currentFocus || !savedNext ? savedNext : currentFocus.stage === "confirmed" && !currentFocus.review_due
    ? null : { ...savedNext, focus: currentFocus.focus ?? savedNext.focus, next: currentFocus.next ?? savedNext.next };
  const examChanges = result?.exam_changes?.filter(({ before, after }) =>
    before.stage !== after.stage || before.practice !== after.practice || before.review_due !== after.review_due ||
    before.missing.length !== after.missing.length);
  const changes = result?.learning_changes ?? [];
  const evidence = result?.learning_details ?? [];
  const details = evidence.filter((skill) => skill.with_hint > 0 || skill.retried > 0 ||
    skill.steps.some(({ before, after, reason }) =>
      before.stage !== after.stage || before.practice !== after.practice || reason === "independent_review"));
  const masteryCount = examChanges
    ? examChanges.filter(({ before, after }) => before.stage !== "confirmed" && after.stage === "confirmed").length
    : evidence.length
    ? evidence.filter((skill) => skill.steps.at(-1)?.after.stage === "confirmed" &&
      skill.steps.some(({ reason }) => reason === "skill_confirmed" || reason === "gap_closed")).length
    : changes.filter((change) => change.before !== "confirmed" && change.after === "confirmed").length;
  const longerSeries = evidence.filter((skill) =>
    skill.steps.reduce((delta, { before, after }) => delta + after.practice - before.practice, 0) > 0 &&
    skill.steps.at(-1)?.after.stage !== "confirmed").length;
  const reviews = evidence.filter((skill) => skill.steps.some(({ reason }) => reason === "independent_review")).length;
  const masteryForm = skillPlural.select(masteryCount);
  const mastery = masteryForm === "one" ? `Закреплён ${masteryCount} навык`
    : `Закреплено ${masteryCount} ${masteryForm === "few" ? "навыка" : "навыков"}`;
  const progress = [
    longerSeries > 0 && `Продвижение в ${longerSeries} ${skillPlural.select(longerSeries) === "one" ? "навыке" : "навыках"}`,
    reviews > 0 && `Повторено после перерыва — ${reviews}`,
  ].filter(Boolean);
  const legacyChanges = evidence.length ? [] : changes.filter((change) => change.before !== change.after);
  const showCoach = session.status === "completed" && !scoredResult && session.mode !== "challenge";
  const nonCredited = examOutcomes?.some(row => !row.credited);
  const [firstAward, ...otherAwards] = awardActions;
  return (
    <section className="ln-screen ln-result ln-server-result">
      <header className="ln-head">
        <h1>{session.status === "abandoned" ? "Занятие закрыто" : session.status === "completed" ? session.mode === "exam" ? "Пробник завершён" : "Тренировка завершена" : "Задание недоступно"}</h1>
      </header>
      {result && (
        <>
          {showCoach && result.total > 0 ? (
            <div className="ln-result-pose bop-summary">
              <Coach identity={session.id} location="result"
                cue={nonCredited && result.correct === result.total ? "allCorrect"
                  : summary(result.total, result.independent, result.correct, examOutcomes?.some(row => row.reason === "wrong"))}>
                <div className="ln-result-score">{result.correct}<span> из {result.total}</span></div>
                <p>Верных ответов</p>
              </Coach>
            </div>
          ) : <div className="ln-result-hero">
            <div>
              {hasWrittenResult && score == null ? (
                <p>Работа завершена без оценки.</p>
              ) : (
                <>
                  <div className="ln-result-score">
                    {score ?? result.correct}{scoreMaximum !== undefined && <span> из {scoreMaximum}</span>}
                  </div>
                  <p>{scoredResult ? "Баллы ОГЭ" : "Верных ответов"}</p>
                </>
              )}
            </div>
          </div>}
          {!hasWrittenResult && (
            <div className="ln-result-stats ln-server-result-stats">
              <div><strong>{result.independent}</strong><small>{examOutcomes ? "С первой попытки без подсказки" : "Самостоятельно"}</small></div>
              {!scoredResult && <div aria-live="polite">
                <strong>{result.xp_pending ? "…" : "+" + result.xp}</strong>
                <small>{result.xp_pending ? "XP начисляются" : examOutcomes ? "XP за активность" : "Получено XP"}</small>
                {!result.xp_pending && result.xp === 0 && result.xp_reasons?.map((reason) => <small key={reason}>{{
                  mode: "В этом режиме XP не начисляется", daily_limit: "Достигнут дневной лимит XP",
                  repeat: "Вариант уже учтён для XP", no_solution: "Нет верных решений",
                }[reason]}</small>)}
              </div>}
            </div>
          )}
          {examOutcomes && <ExamResultWork outcomes={examOutcomes} changes={result.exam_changes ?? []}
            next={next} nextState={currentFocus ?? undefined} onNext={onNextFocus} busy={busy} />}
          {!examOutcomes && (!scoredResult || !!examChanges?.length) && (
            <div className="ln-result-summary">
              {examChanges ? <p>{masteryCount > 0 ? `Закреплено типов — ${masteryCount}`
                : examChanges.length ? "Прогресс по типам обновился" : "Без изменений в освоении типов"}</p> : <>
                {masteryCount > 0 && <p>{mastery}</p>}
                {(progress.length > 0 || masteryCount === 0) &&
                  <p>{progress.length ? progress.join(" · ") : "Без продвижения по навыкам"}</p>}
              </>}
              {legacyMasteryResult && <>
                <p>Закрепление в этом итоге показано по прежним правилам.</p>
                <a className="ln-text-button" href={progressHash()}>
                  Текущий учебный прогресс <ArrowRight size={16} aria-hidden="true" />
                </a>
              </>}
            </div>
          )}
        </>
      )}
      <button className={examOutcomes ? "ln-secondary" : "ln-primary ln-result-exit"} type="button" onClick={exit}>
        {session.mode === "exam" ? "К пробникам" : "К практике"} <ArrowRight size={18} aria-hidden="true" />
      </button>
      {result && firstAward}
      {result && ((examChanges ? examChanges.length > 0 : !scoredResult && (details.length > 0 || legacyChanges.length > 0)) || otherAwards.length > 0) && (
        <details key={session.id} className="ln-server-result-details">
          <summary><ChevronRight size={17} aria-hidden="true" /> {examOutcomes ? "Изменения по типам" : "Подробности тренировки"}</summary>
          {examChanges ? examChanges.length > 0 && <ul className="ln-skill-changes" aria-label="Изменения по типам ОГЭ">
            {examChanges.map(({ number, title, type_id, before, after }) => {
              const next = examTypeNext(after);
              const missing = examMissingNote(after);
              const previous = examTypeLabel(before);
              const current = examTypeLabel(after);
              return <li key={type_id ?? `${number}:${title}`}>
                <strong>№{number} · {title}</strong>
                <span>{previous === current ? current : `${previous} → ${current}`}</span>
                <small>{examTypeEvidence(after)}</small>
                {next && <small>{next}</small>}
                {missing && <small>{missing}</small>}
              </li>;
            })}
          </ul> : !scoredResult && (details.length > 0 || legacyChanges.length > 0) && (
            <ul className="ln-skill-changes" aria-label="Изменения по навыкам">
              {details.map((skill) => <SkillProgress key={skill.family_id} skill={skill} />)}
              {legacyChanges.map((change) => (
                <li key={change.family_id}>
                  <strong>{change.title}</strong>
                  <span>Было «{stageLabel[change.before] ?? "Нет данных"}» · Стало «{stageLabel[change.after] ?? "Нет данных"}»</span>
                  {change.after === "practice" && change.practice > 0 &&
                    <small>Серия {change.practice}</small>}
                </li>
              ))}
            </ul>
          )}
          {otherAwards}
        </details>
      )}
    </section>
  );
}
