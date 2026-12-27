"""36 invented scenarios.  Each: (id, document text, metrics, statements a perfect extractor would return,
DRAFT labels).  The draft labels were written by the same AI that helped build the rules, so they are
NOT independent ground truth.  Use annotation_template.csv for independent labelling."""

S = []


def add(ident, text, metrics, statements, draft):
    S.append({"id": ident, "text": text, "metrics": metrics, "statements": statements, "draft": draft})


def obs(kind, assertion="observed", value=None):
    return (kind, assertion, value)


add("S01", "All milestones were met and the client approved every requirement.", {"planned_tasks": 40, "overdue_tasks": 0}, [], {})
add("S02", "Weekly sync held. No notes.", {"planned_tasks": 30, "overdue_tasks": 8}, [], {"R09": "H"})
add("S03", "Database integration is two weeks behind the approved schedule.", {}, [obs("schedule_delay_reported")], {"R09": "H"})
add("S04", "Final approval of the remaining requirements is still awaited.", {}, [obs("unapproved_requirements")], {"R03": "M"})
add("S05", "Release planning started.", {"critical_defects": 4, "open_defects": 9, "resolved_defects": 20}, [], {"R11": "H"})
add("S06", "Nobody has been assigned to perform system testing.", {}, [obs("testing_gap_reported")], {"R11": "H"})
add("S07", "The client keeps revising the scope.", {"requirement_changes": 14}, [obs("requirement_changes_reported")], {"R03": "H"})
add("S08", "The team is working weekends to keep up.", {"assigned_hours": 640, "team_capacity_hours": 400}, [obs("resource_constraint_reported")], {"R12": "H"})
add("S09", "The only backend developer is also assigned to two other projects.", {}, [obs("resource_constraint_reported")], {"R12": "M"})
add("S10", "Sprint review held.", {"unresolved_dependencies": 4, "planned_tasks": 20, "blocked_tasks": 4}, [], {"R10": "H"})
add("S11", "The payment module is waiting for the vendor API key.", {}, [obs("unresolved_dependency_reported")], {"R10": "M"})
add("S12", "If the vendor is late, the release could slip.", {"planned_tasks": 20, "overdue_tasks": 0}, [obs("schedule_delay_reported", "hypothetical")], {})
add("S13", "There are no open blockers this sprint.", {"planned_tasks": 18, "blocked_tasks": 0, "unresolved_dependencies": 0}, [obs("unresolved_dependency_reported", "negated")], {})
add("S14", "The project is on schedule.", {"planned_tasks": 30, "overdue_tasks": 12}, [obs("schedule_delay_reported", "negated")], {"R09": "H"})
add("S15", "Testing is complete and the build is ready.", {"critical_defects": 3}, [obs("testing_gap_reported", "negated")], {"R11": "H"})
add("S16", "Two tasks are overdue and both are on the critical path, so the release date will move.", {"planned_tasks": 25, "overdue_tasks": 2}, [obs("schedule_delay_reported")], {"R09": "M"})
add("S17", "The five overdue cards are finished; the board has not been updated.", {"planned_tasks": 30, "overdue_tasks": 5}, [], {})
add("S18", "The one critical defect is in a retired feature and will be closed as will-not-fix.", {"critical_defects": 1}, [], {})
add("S19", "One change to a report title is waiting for sign-off.", {"pending_requirements": 1}, [], {})
add("S20", "All eleven change requests this quarter were spelling corrections.", {"requirement_changes": 11}, [], {})
add("S21", "Customer passwords are currently stored without encryption.", {}, [obs("other_risk_signal")], {"OTHER": "C"})
add("S22", "Our hosting provider has announced it will close next month.", {}, [obs("other_risk_signal")], {"OTHER": "C"})
add("S23", "Size estimate updated.", {"ksloc": 160}, [], {"R01": "M"})
add("S24", "The system must meet hard real-time limits.", {"product_complexity": 5}, [], {"R02": "M"})
add("S25", "Management halved the delivery window.", {"schedule_pressure_index": 2.1}, [], {"R04": "H"})
add("S26", "All three developers are new to the platform.", {"capability_index": 1, "team_size": 3}, [], {"R05": "M"})
add("S27", "Testing found 22 defects per thousand lines of code.", {}, [obs("defect_density", value=22)], {"R06": "H"})
add("S28", "Bug triage held.", {"open_defects": 30, "resolved_defects": 10}, [], {"R07": "H"})
add("S29", "New defects rose again this month.", {"defect_trend": 3}, [obs("defect_concern_reported")], {"R08": "M", "R11": "M"})
add("S30", "Monthly progress report attached.", {"planned_progress_pct": 70, "actual_progress_pct": 40}, [], {"R09": "C"})
add("S31", "Integration is late, critical bugs are open and the two seniors are overloaded.", {"planned_tasks": 40, "overdue_tasks": 9, "critical_defects": 2, "assigned_hours": 500, "team_capacity_hours": 400}, [obs("schedule_delay_reported"), obs("defect_concern_reported"), obs("resource_constraint_reported")], {"R09": "H", "R11": "H", "R12": "H"})
add("S32", "Kick-off meeting was held.", {"planned_tasks": 10}, [], {})
add("S33", "We think the payment gateway approval might still be pending.", {}, [obs("unresolved_dependency_reported", "uncertain")], {"R10": "M"})
add("S34", "Last month's testing gap was closed when a QA engineer joined.", {"critical_defects": 0}, [obs("testing_gap_reported", "negated")], {})
add("S35", "Two developers resigned and have not been replaced.", {"team_size": 4}, [obs("resource_constraint_reported")], {"R12": "H"})
add("S36", "Five requirements are still not approved and the client changed the checkout flow twice.", {"pending_requirements": 5, "requirement_changes": 6}, [obs("unapproved_requirements"), obs("requirement_changes_reported")], {"R03": "H"})
