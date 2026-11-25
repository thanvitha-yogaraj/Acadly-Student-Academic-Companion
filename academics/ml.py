import numpy as np

def predict_attendance(past_percentages, upcoming_classes=5):
    # A simple trend-based baseline. Replace with a trained model when enough
    # labeled historical data is available; never present this as certainty.
    values = np.asarray(past_percentages, dtype=float)
    if len(values) < 5:
        return {"available": False, "message": "Record at least 5 attendance observations to enable an estimate."}
    if np.any((values < 0) | (values > 100)):
        raise ValueError("Attendance percentages must be between 0 and 100.")
    estimate = float(np.clip(np.mean(values[-5:]), 0, 100))
    return {"available": True, "estimated_percentage": round(estimate, 1),
            "message": f"Baseline estimate for the next {upcoming_classes} classes, assuming a similar attendance pattern."}
