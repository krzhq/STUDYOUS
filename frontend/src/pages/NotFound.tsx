import { Link } from "react-router-dom";
import { ArrowUpRight } from "lucide-react";
import { useI18n } from "../i18n";

export function NotFound() {
  const { t } = useI18n();
  return (
    <section className="not-found container" aria-labelledby="not-found-title">
      <span className="eyebrow">STUDYOUS · PAGE NOT FOUND</span>
      <div className="not-found-art">
        <p className="not-found-caption">
          Even knowledge
          <br />
          has its limit.
        </p>
        <h1 id="not-found-title" className="focus-word not-found-number">
          <span>404</span>
        </h1>
        <p className="not-found-caption">
          Not on
          <br />
          the syllabus.
        </p>
      </div>
      <Link className="button primary" to="/">
        {t("home")} <ArrowUpRight size={17} />
      </Link>
      <span className="not-found-note eyebrow">
        A LITTLE LOST. STILL CURIOUS.
      </span>
    </section>
  );
}
