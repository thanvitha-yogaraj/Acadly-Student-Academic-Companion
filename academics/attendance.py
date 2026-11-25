def attendance_summary(records):
    total = len(records)
    attended = sum(1 for r in records if r.status == "P")
    percentage = (attended / total * 100) if total else 0
    # Minimum consecutive future classes, all attended, needed to reach 85%.
    needed = 0 if percentage >= 85 else max(0, int((0.85 * total - attended + 0.849999) // 0.15))
    possible = percentage >= 85 or (attended + needed) / (total + needed) >= 0.85
    return {"total": total, "attended": attended, "absent": total-attended,
            "percentage": round(percentage, 2), "safe": percentage >= 85,
            "classes_needed": needed if possible else None}
