import "./training-status.css";

type StatusProps = {
  title: string;
  detail?: string;
  kind?: "loading" | "error";
  onRetry?: () => void;
};

export function TrainingStatus({ title, detail, kind = "loading", onRetry }: StatusProps) {
  const failed = kind === "error";
  return (
    <section className="training-status" aria-label={title}>
      <img src={failed ? "./bop/think.webp" : "./bop/tablet.webp"} width="124" height="124" alt="" />
      <div>
        <h1 role={failed ? "alert" : "status"}>{title}</h1>
        {detail && <p>{detail}</p>}
        {onRetry ? (
          <button type="button" className="nx-action training-retry" onClick={onRetry}>Повторить</button>
        ) : !failed && <span className="training-wait" aria-hidden="true" />}
      </div>
    </section>
  );
}
