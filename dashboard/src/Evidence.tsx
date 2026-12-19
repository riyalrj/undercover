import { getCustomer, getPolicy, useApi } from "./api";
import { day, label, money } from "./format";
import type { Claim, Customer, Policy } from "./types";

function Items({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>Items claimed</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col">Category</th>
            <th scope="col" className="amount">
              Amount
            </th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{label(item.category)}</td>
              <td className="amount">{money(item.amount)}</td>
            </tr>
          ))}
          <tr className="total">
            <th scope="row" colSpan={2}>
              Total claimed
            </th>
            <td className="amount">{money(claim.amount_claimed)}</td>
          </tr>
        </tbody>
      </table>
    </section>
  );
}

function Documents({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel documents">
      <h2>Documents</h2>
      {claim.documents.map((document) => (
        <article key={document.name}>
          <h3>{document.name}</h3>
          <p>{document.content}</p>
        </article>
      ))}
    </section>
  );
}

function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  const { plan, trip } = policy;
  const limits = [
    [
      "Trip cancellation and interruption, maximum",
      money(plan.trip_cancellation_max),
    ],
    [
      "Trip delay, waiting period",
      `${String(plan.trip_delay_waiting_hours)} hours`,
    ],
    ["Trip delay, maximum", money(plan.trip_delay_max)],
    [
      "Baggage delay, waiting period",
      `${String(plan.baggage_delay_waiting_hours)} hours`,
    ],
    ["Baggage delay, maximum", money(plan.baggage_delay_max)],
    ["Baggage and personal effects, maximum", money(plan.baggage_max)],
    ["Per-item limit", money(plan.per_item_limit)],
    ["Passport and travel documents, maximum", money(plan.passport_max)],
    ["Emergency medical, maximum", money(plan.emergency_medical_max)],
    ["Deductible", money(plan.deductible)],
  ];
  return (
    <section className="panel">
      <h2>Policy</h2>
      <dl className="facts">
        <div>
          <dt>Policy</dt>
          <dd className="mono">{policy.policy_id}</dd>
        </div>
        <div>
          <dt>Plan</dt>
          <dd>{plan.name}</dd>
        </div>
        <div>
          <dt>Bought</dt>
          <dd>{day(policy.purchased_on)}</dd>
        </div>
        <div>
          <dt>Trip</dt>
          <dd>
            {trip.destination}, {day(trip.departs_on)} to {day(trip.returns_on)}
          </dd>
        </div>
        <div>
          <dt>Trip cost</dt>
          <dd>{money(trip.trip_cost)}</dd>
        </div>
        <div>
          <dt>Travelers</dt>
          <dd>{policy.travelers.join(", ")}</dd>
        </div>
      </dl>
      <h3>Add-ons</h3>
      {policy.add_ons.length === 0 && <p>None.</p>}
      {policy.add_ons.map((addOn) => (
        <p key={addOn.name}>
          {addOn.name}. {addOn.effect}{" "}
          {addOn.electronics_per_item_limit &&
            money(addOn.electronics_per_item_limit)}
        </p>
      ))}
      <h3>Plan limits</h3>
      <table>
        <tbody>
          {limits.map(([name, limit]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td className="amount">{limit}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function History({ customer }: Readonly<{ customer: Customer }>) {
  return (
    <section className="panel">
      <h2>Claim history</h2>
      <p>
        {customer.name}, a customer since {day(customer.customer_since)}.
        {customer.previous_claims.length === 0 && " No earlier claims."}
      </p>
      {customer.previous_claims.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">Claim</th>
              <th scope="col">Filed</th>
              <th scope="col">Summary</th>
              <th scope="col">Outcome</th>
              <th scope="col" className="amount">
                Paid
              </th>
            </tr>
          </thead>
          <tbody>
            {customer.previous_claims.map((previous) => (
              <tr key={previous.claim_id}>
                <td className="mono">{previous.claim_id}</td>
                <td>{day(previous.filed_on)}</td>
                <td>{previous.summary}</td>
                <td>{label(previous.outcome)}</td>
                <td className="amount">{money(previous.amount_paid)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

/** Everything a handler would read to decide the claim. */
export function Evidence({ claim }: Readonly<{ claim: Claim }>) {
  const claimId = claim.claim_id;
  const { data: policy } = useApi(getPolicy, { id: claimId });
  const { data: customer } = useApi(getCustomer, { id: claimId });
  return (
    <div className="evidence">
      <section className="panel">
        <h2>The customer&apos;s story</h2>
        <blockquote>{claim.story}</blockquote>
      </section>
      <Items claim={claim} />
      <Documents claim={claim} />
      {policy && <PolicyPanel policy={policy} />}
      {customer && <History customer={customer} />}
    </div>
  );
}
