# ROI model

The ROI calculator (`POST /api/roi/calculate`, *ROI Calculator* page) is a transparent **scenario estimate**. Every input is a user assumption. BuildSignal does not supply labour costs, project counts or savings figures, and recovered labour capacity is not presented as cash savings.

## Inputs

| Input | Meaning |
|---|---|
| Weekly activities | Activities reviewed per week across the team |
| Current minutes per activity | Time spent today checking an activity's supporting records |
| Expected minutes after | Time spent reviewing BuildSignal findings and evidence instead |
| Working weeks | Weeks per year (1–53) |
| Loaded hourly cost | The organisation's own assumption |
| Adoption % | Share of activities actually checked through BuildSignal |
| Implementation cost | One-time setup, integration and training |
| Annual operating cost | Hosting, support and maintenance |

The UI's starting values are illustrative placeholders, labelled as such.

## Formulas

```
minutes_saved                = max(current_minutes − expected_minutes, 0)
annual_hours_recovered       = weekly_activities × (minutes_saved / 60) × working_weeks × adoption
annual_labor_capacity_value  = annual_hours_recovered × loaded_hourly_cost
net_annual_value             = annual_labor_capacity_value − annual_operating_cost
first_year_net_benefit       = net_annual_value − implementation_cost
break_even_weeks             = implementation_cost ÷ (net_annual_value ÷ working_weeks)   (only when positive)
```

Worked example (as tested): 100 activities × (6 min ÷ 60) × 50 weeks × 50% = **250 hours**; × $80 = $20,000 capacity value; − $5,000 operating = $15,000 net annual value; − $20,000 implementation = −$5,000 first-year net; break-even ≈ 66.7 working weeks.

## Sensitivity

A 4 × 4 grid varies minutes saved (50%, 75%, 100%, 125% of the input) against adoption (25%, 50%, 75%, 100%) and reports annual hours, net annual value and first-year net for each cell.

## Caveats

- Recovered hours are capacity that may be redirected; they are not guaranteed cash savings.
- Time-per-activity values should come from observation, not optimism.
- Indirect effects (fewer late discoveries, avoided rework) are not modelled because no evidence for them exists in this prototype.

A CSV export of the scenario (formula-injection safe) is available from the page or `POST /api/roi/export.csv`.
