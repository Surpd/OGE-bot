import { Tabs } from "@base-ui/react/tabs";
import { scenes } from "../questions";
import type { Question } from "../questions";
import { MathText } from "../MathText";
import { MaterialImage, MaterialPreview } from "./material-viewer";

const assets = import.meta.glob("../question-assets/*", {
  eager: true,
  query: "?url",
  import: "default",
}) as Record<string, string>;

const fileUrl = (file: string) => assets[`../question-assets/${file}`];

export const storyNames: Record<string, string> = {
  TYRES: "Автомобильные шины",
  FLAT: "План квартиры",
  TARIFF: "Мобильный тариф",
};

const storyImageLabels: Record<string, [string, string]> = {
  "tyres-1.png": ["Схема", "Размеры автомобильного колеса"],
  "flat-1.png": ["План", "План квартиры из условия"],
  "flat-2.svg": ["Схема", "План квартиры с обозначениями"],
  "tariff-1.svg": ["График", "Расход минут, сообщений и интернета по месяцам"],
  "tariff-2.svg": ["Тарифы", "Тарифы домашнего интернета"],
};

function Table({ rows }: { rows: string[][] }) {
  const [dimensions, ...diameters] = rows[0];
  const [width, diameter] = dimensions.split(" \\ ");
  return (
    <table className="ln-source-table">
      <caption>Допустимые размеры шин по ширине и диаметру диска</caption>
      <thead>
        <tr>
          <th rowSpan={2}>{width}</th>
          <th colSpan={diameters.length} scope="colgroup">{diameter}</th>
        </tr>
        <tr>
          {diameters.map((value) => <th key={value} scope="col">{value}</th>)}
        </tr>
      </thead>
      <tbody>
        {rows.slice(1).map(([row, ...cells]) => (
          <tr key={row}>
            <th scope="row">{row}</th>
            {cells.map((cell, index) => (
                <td key={index}>
                  {cell.split("; ").map((size, position, parts) => (
                    <span className="ln-table-size" key={size}>{size}{position < parts.length - 1 ? ";" : ""}</span>
                  ))}
                </td>
              ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function LocalStory({
  story,
  selected,
  onSelect,
}: {
  story: string;
  selected?: string;
  onSelect?: (material: string) => void;
}) {
  const scene = scenes[story];
  if (!scene) return null;
  const tabs = [
    { id: "description", label: "Описание" },
    ...(scene.table ? [{ id: "table", label: "Таблица" }] : []),
    ...scene.images.map((image, index) => ({
      id: image,
      label: storyImageLabels[image]?.[0] ?? `Материал ${index + 1}`,
    })),
  ];
  const tab = tabs.some(({ id }) => id === selected) ? selected : "description";
  return (
    <section className="ln-story-materials" aria-label="Общие материалы сюжета">
      <Tabs.Root value={onSelect ? tab : undefined} defaultValue={onSelect ? undefined : "description"} onValueChange={(value) => onSelect?.(String(value))}>
        <Tabs.List className="ln-material-tabs" aria-label="Общие материалы">
          {tabs.map(({ id, label }) => <Tabs.Tab key={id} value={id}>{label}</Tabs.Tab>)}
        </Tabs.List>
        <Tabs.Panel value="description" className="ln-material-text">
          <MathText text={scene.context} />
        </Tabs.Panel>
        {scene.table && (
          <Tabs.Panel value="table">
            <MaterialPreview label="Таблица размеров шин" enlarged={<Table rows={scene.table} />}>
              <div className="ln-table-scroll" tabIndex={0} role="region" aria-label="Таблица размеров шин">
                <Table rows={scene.table} />
              </div>
            </MaterialPreview>
          </Tabs.Panel>
        )}
        {scene.images.map((file, index) => (
          <Tabs.Panel key={file} value={file}>
            <MaterialImage src={fileUrl(file)} label={storyImageLabels[file]?.[1] ?? `Материал ${index + 1} к заданиям №1–5`} />
          </Tabs.Panel>
        ))}
      </Tabs.Root>
    </section>
  );
}

export function LocalDrawing({ question }: { question: Question }) {
  if (!question.image) return null;
  const label = question.imageAlt ?? (question.no === 11
    ? "Графики функций"
    : question.no === 13
      ? "Варианты решения на числовой прямой"
      : `Рисунок к заданию №${question.no}`);
  return <MaterialImage src={fileUrl(question.image)} label={label} />;
}

export function LocalSolution({ question }: { question: Question }) {
  return (
    <div className="ln-note ln-solution">
      <strong>Разбор</strong>
      <p><MathText text={question.solution} /></p>
      <p><b>Ответ</b> <MathText text={question.answer} /></p>
      {question.solutionImage && (
        <MaterialImage
          src={fileUrl(question.solutionImage)}
          label={question.solutionImageAlt ?? "Рисунок к разбору"}
        />
      )}
    </div>
  );
}
