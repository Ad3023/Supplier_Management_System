const statusActions = {
  pending: [
    { status: 'approved', label: 'Approve', style: 'primary' },
    { status: 'rejected', label: 'Reject', style: 'secondary' },
  ],
  approved: [{ status: 'suspended', label: 'Suspend', style: 'secondary' }],
  suspended: [{ status: 'approved', label: 'Reactivate', style: 'primary' }],
  rejected: [],
}

export default function BusinessBuyerTable({ buyers, busyBuyer, onAction }) {
  return (
    <div className="table-scroll">
      <table className="users-table buyers-table">
        <thead>
          <tr><th>Company</th><th>Contact</th><th>Integration</th><th>Status</th><th>Actions</th></tr>
        </thead>
        <tbody>
          {buyers.map((buyer) => (
            <tr key={buyer.id}>
              <td>
                <strong>{buyer.company_name}</strong>
                <span className="buyer-subtext">{buyer.registration_number || 'Registration not provided'}</span>
              </td>
              <td>
                {buyer.contact_name}
                <span className="buyer-subtext">{buyer.email}</span>
              </td>
              <td>
                {buyer.api_base_url
                  ? <a href={buyer.api_base_url} target="_blank" rel="noreferrer">{buyer.api_base_url}</a>
                  : 'Not configured'}
                {buyer.api_key_prefix && <span className="buyer-subtext">Key prefix: {buyer.api_key_prefix}</span>}
              </td>
              <td><span className={`buyer-status ${buyer.status}`}>{buyer.status}</span></td>
              <td>
                <div className="buyer-actions">
                  {(statusActions[buyer.status] || []).map((action) => (
                    <button
                      key={action.status}
                      type="button"
                      className={action.style === 'primary' ? 'primary-button compact-button' : 'secondary-button compact-button'}
                      disabled={busyBuyer === buyer.id}
                      onClick={() => onAction(buyer, action.status)}
                    >
                      {action.label}
                    </button>
                  ))}
                  {buyer.status === 'approved' && (
                    <button
                      type="button"
                      className="secondary-button compact-button"
                      disabled={busyBuyer === buyer.id}
                      onClick={() => onAction(buyer, 'rotate')}
                    >
                      Rotate key
                    </button>
                  )}
                  <button
                    type="button"
                    className="secondary-button compact-button"
                    disabled={busyBuyer === buyer.id}
                    onClick={() => onAction(buyer, 'delete')}
                  >
                    Delete
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
