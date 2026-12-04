export const activityPeriods = ["24h", "7d", "30d", "90d", "all"] as const;
export type ActivityPeriod = (typeof activityPeriods)[number];
export type ActivitySource = "archive" | "mi_fitness" | "android" | "health_connect";

export const mainMetrics = ["steps", "distance", "sleep", "heart_rate", "spo2"] as const;
export const archiveMetrics = ["active_calories", "stress", "resting_heart_rate"] as const;
export type ActivityMetric = (typeof mainMetrics)[number] | (typeof archiveMetrics)[number];

export type ActivityPoint = {
  at: string;
  day: string | null;
  value: number | null;
  low?: number | null;
  high?: number | null;
  count: number;
  coverage_days?: number;
  partial: boolean;
};

export type ActivitySeries = {
  metric: ActivityMetric;
  source: ActivitySource;
  unit: string;
  points: ActivityPoint[];
  latest?: { at: string; value: number | null; partial: boolean } | null;
};

export type SleepStage = { start: string; end: string; stage: string };

export type SleepSession = {
  start: string;
  end: string;
  source: ActivitySource;
  value: number | null;
  stages: SleepStage[];
  score?: number | null;
};

export type ActivityData = {
  period: ActivityPeriod;
  timezone: string;
  last_measurement_at: string | null;
  last_imported_at?: string | null;
  last_synced_at?: string | null;
  series: ActivitySeries[];
  sleep_sessions: SleepSession[];
  workouts: { start: string; end: string | null; source: ActivitySource; label: string; minutes: number | null }[];
};

const messages = {
  pl: {
    tab: "Aktywność użytkownika", shortTab: "Aktywność", range: "Zakres aktywności", loading: "Wczytywanie danych…",
    error: "Nie udało się odczytać danych aktywności.", retry: "Spróbuj ponownie",
    empty: "Brak danych w wybranym zakresie.", noLive: "Dane archiwalne", latest: "Ostatni pomiar", imported: "Ostatni import", synced: "Ostatnia synchronizacja z telefonu",
    details: "Pokaż dane", time: "Czas", source: "Źródło", value: "Wartość", noValue: "Brak pomiaru",
    partial: "Niepełny okres", coverage: "Dni z danymi", daySamples: "Liczba próbek",
    perMonth: "Według miesięcy", perDay: "Według dni", raw: "Odczyty", perHour: "Według godzin",
    lastSession: "Przebieg sesji snu", sleepNight: "Sesja snu", workoutName: "Aktywność", archiveDetails: "Szczegóły archiwum",
    phases: "Fazy snu", score: "Wynik snu", noStages: "Brak danych o fazach.", workouts: "Treningi",
    periods: { "24h": "24 godziny", "7d": "7 dni", "30d": "30 dni", "90d": "90 dni", all: "Całość" },
    sources: { archive: "Archiwum Mi Fitness", mi_fitness: "Mi Fitness", android: "Android", health_connect: "Health Connect · suma dobowa" },
    metrics: { steps: "Kroki", sleep: "Sen", heart_rate: "Tętno", spo2: "SpO₂",
      distance: "Dystans", active_calories: "Kalorie aktywne", stress: "Stres",
      resting_heart_rate: "Tętno spoczynkowe" },
    stages: { awake: "Czuwanie", light: "Lekki", deep: "Głęboki", rem: "REM",
      sleeping: "Sen", unknown: "Nieznana faza" },
    workoutTypes: { outdoor_walking: "Spacer na zewnątrz", free_training: "Trening dowolny" },
  },
  en: {
    tab: "User activity", shortTab: "Activity", range: "Activity range", loading: "Loading activity…",
    error: "Activity data could not be loaded.", retry: "Try again",
    empty: "No data in the selected range.", noLive: "Archive data", latest: "Latest measurement", imported: "Latest import", synced: "Last sync from phone",
    details: "Show data", time: "Time", source: "Source", value: "Value", noValue: "No measurement",
    partial: "Partial period", coverage: "Days with data", daySamples: "Sample count",
    perMonth: "By month", perDay: "By day", raw: "Readings", perHour: "By hour",
    lastSession: "Sleep session timeline", sleepNight: "Sleep session", workoutName: "Activity", archiveDetails: "Archive details",
    phases: "Sleep stages", score: "Sleep score", noStages: "No sleep stage data.", workouts: "Workouts",
    periods: { "24h": "24 hours", "7d": "7 days", "30d": "30 days", "90d": "90 days", all: "All time" },
    sources: { archive: "Mi Fitness archive", mi_fitness: "Mi Fitness", android: "Android", health_connect: "Health Connect · daily total" },
    metrics: { steps: "Steps", sleep: "Sleep", heart_rate: "Heart rate", spo2: "SpO₂",
      distance: "Distance", active_calories: "Active calories", stress: "Stress",
      resting_heart_rate: "Resting heart rate" },
    stages: { awake: "Awake", light: "Light", deep: "Deep", rem: "REM",
      sleeping: "Asleep", unknown: "Unknown stage" },
    workoutTypes: { outdoor_walking: "Outdoor walk", free_training: "Free training" },
  },
  de: {
    tab: "Nutzeraktivität", shortTab: "Aktivität", range: "Zeitraum", loading: "Aktivitätsdaten werden geladen…",
    error: "Aktivitätsdaten konnten nicht geladen werden.", retry: "Erneut versuchen",
    empty: "Keine Daten im gewählten Zeitraum.", noLive: "Archivdaten", latest: "Letzte Messung", imported: "Letzter Import", synced: "Letzte Synchronisierung vom Handy",
    details: "Daten anzeigen", time: "Zeit", source: "Quelle", value: "Wert", noValue: "Keine Messung",
    partial: "Unvollständiger Zeitraum", coverage: "Tage mit Daten", daySamples: "Anzahl der Messungen",
    perMonth: "Nach Monat", perDay: "Nach Tag", raw: "Messwerte", perHour: "Nach Stunde",
    lastSession: "Verlauf der Schlafsitzung", sleepNight: "Schlafsitzung", workoutName: "Aktivität", archiveDetails: "Archivdetails",
    phases: "Schlafphasen", score: "Schlafbewertung", noStages: "Keine Schlafphasendaten.", workouts: "Trainingseinheiten",
    periods: { "24h": "24 Stunden", "7d": "7 Tage", "30d": "30 Tage", "90d": "90 Tage", all: "Gesamter Zeitraum" },
    sources: { archive: "Mi Fitness-Archiv", mi_fitness: "Mi Fitness", android: "Android", health_connect: "Health Connect · Tagessumme" },
    metrics: { steps: "Schritte", sleep: "Schlaf", heart_rate: "Herzfrequenz", spo2: "SpO₂",
      distance: "Strecke", active_calories: "Aktive Kalorien", stress: "Stress",
      resting_heart_rate: "Ruheherzfrequenz" },
    stages: { awake: "Wach", light: "Leicht", deep: "Tief", rem: "REM",
      sleeping: "Schlafend", unknown: "Unbekannte Schlafphase" },
    workoutTypes: { outdoor_walking: "Spaziergang im Freien", free_training: "Freies Training" },
  },
};

export function activityCopy(language: string) {
  return messages[language as keyof typeof messages] ?? messages.en;
}

export type ActivityCopy = ReturnType<typeof activityCopy>;

export function formatValue(value: number, unit: string, language: string) {
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: unit === "steps" ? 0 : 1 });
  if (unit === "min" && value >= 60) {
    const minutes = Math.round(value);
    const hoursText = new Intl.NumberFormat(language, { style: "unit", unit: "hour" }).format(Math.floor(minutes / 60));
    const minutesText = new Intl.NumberFormat(language, { style: "unit", unit: "minute" }).format(minutes % 60);
    return minutes % 60 > 0 ? hoursText + " " + minutesText : hoursText;
  }
  if (unit === "m" && value >= 1000) return number.format(value / 1000) + " km";
  const suffix = unit === "score" || unit === "steps" ? "" : unit;
  return suffix ? number.format(value) + " " + suffix : number.format(value);
}

export function stageName(stage: string, copy: ActivityCopy) {
  return copy.stages[stage as keyof ActivityCopy["stages"]] ?? copy.stages.unknown;
}

export function sleepSegments(session: SleepSession) {
  const start = Date.parse(session.start);
  const end = Date.parse(session.end);
  if (!(end > start)) return [];

  function segment(from: number, to: number, stage: string) {
    return { start: from, end: to, stage, width: (to - from) / (end - start) * 100 };
  }

  const stages = session.stages.map(stage => ({
    start: Math.max(start, Date.parse(stage.start)), end: Math.min(end, Date.parse(stage.end)), stage: stage.stage,
  })).filter(stage => stage.end > stage.start).sort((a, b) => a.start - b.start);
  const result = [];
  let cursor = start;
  for (const stage of stages) {
    if (stage.start > cursor) result.push(segment(cursor, stage.start, "unknown"));
    const from = Math.max(cursor, stage.start);
    if (stage.end <= from) continue;
    result.push(segment(from, stage.end, stage.stage));
    cursor = stage.end;
  }
  if (cursor < end) result.push(segment(cursor, end, "unknown"));
  return result;
}

export function activitySourceColors(theme: string): Record<ActivitySource, string> {
  return theme === "venom-light" ? { archive: "#475569", mi_fitness: "#0369a1", android: "#a21caf", health_connect: "#047857" }
    : { archive: "#94a3b8", mi_fitness: "#38bdf8", android: "#e879f9", health_connect: "#34d399" };
}
