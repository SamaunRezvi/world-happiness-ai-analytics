import { AnomalyDetectionSection } from "../components/AnomalyDetectionSection";
import { ComparativeAnalysisSection } from "../components/ComparativeAnalysisSection";

/**
 * Task D: Advanced Features -- Comparative Analysis (D1) and Anomaly
 * Detection (D2), each a clearly separated section on its own tab so
 * they're demonstrable independently of the AI Assistant / dashboard
 * charts, per the rubric's "demonstrably functional in the live demo"
 * requirement.
 */
export function AdvancedTab() {
  return (
    <div>
      <div className="page-head">
        <p className="page-eyebrow">Advanced</p>
        <h1 className="page-title">Compare &amp; detect anomalies</h1>
        <p className="page-sub">Compare two subsets of the dataset, or scan a metric for statistical outliers.</p>
      </div>
      <div className="flex flex-col gap-4">
        <ComparativeAnalysisSection />
        <AnomalyDetectionSection />
      </div>
    </div>
  );
}
