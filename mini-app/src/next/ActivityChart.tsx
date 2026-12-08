import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const dayFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
});

function fromDay(day: string) {
  return new Date(`${day}T12:00:00`);
}

export default function ActivityChart({
  data,
  metric,
}: {
  data: { day: string; value: number }[];
  metric: { title: string; unit: string };
}) {
  return (
    <ResponsiveContainer
      width="100%"
      height="100%"
      minWidth={0}
      initialDimension={{ width: 300, height: 165 }}
    >
      <BarChart
        accessibilityLayer
        title={`${metric.title} по дням`}
        data={data}
        margin={{ top: 4, right: 6, bottom: 1, left: 0 }}
      >
        <CartesianGrid vertical={false} stroke="var(--line, #e1d9cf)" />
        <XAxis
          dataKey="day"
          tickFormatter={(day: string) => String(fromDay(day).getDate())}
          tickLine={false}
          axisLine={false}
          interval={0}
        />
        <YAxis
          allowDecimals={false}
          domain={[0, (max: number) => Math.max(max, 1)]}
          width={34}
          tickLine={false}
          axisLine={false}
        />
        <Tooltip
          cursor={{ fill: "#f1e7de" }}
          labelFormatter={(day) => dayFormat.format(fromDay(String(day)))}
          formatter={(value) => [`${value} ${metric.unit}`, metric.title]}
          isAnimationActive={false}
        />
        <Bar
          dataKey="value"
          name={metric.title}
          fill="var(--accent, #ff642e)"
          radius={[4, 4, 0, 0]}
          maxBarSize={38}
          isAnimationActive={false}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}
