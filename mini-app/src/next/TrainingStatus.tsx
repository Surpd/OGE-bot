import "./training-status.css";

type StatusProps = {
  title: string;
  detail?: string;
  onRetry?: () => void;
};

export function TrainingStatus({ title, detail, onRetry }: StatusProps) {
  return (
    <section className="training-status" aria-label={title}>
      <img src={onRetry ? "./bop/think.webp" : "./bop/tablet.webp"} width="124" height="124" alt="" />
      <div>
        <h1 role={onRetry ? "alert" : "status"}>{title}</h1>
        {detail && <p>{detail}</p>}
        {onRetry ? (
          <button type="button" className="nx-action training-retry" onClick={onRetry}>Повторить</button>
        ) : <span className="training-wait" aria-hidden="true" />}
      </div>
    </section>
  );
}
