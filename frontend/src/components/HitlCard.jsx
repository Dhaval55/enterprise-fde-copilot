export default function HitlCard({ orderId, amount, onApprove, onReject }) {
  return (
    <div className="mt-3 sm:mt-4 p-3 sm:p-5 rounded-xl border border-amber-200 bg-amber-50 shadow-sm">
      <div className="flex items-start gap-3">
        <div className="mt-0.5">
          <svg className="h-6 w-6 text-amber-600" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
        </div>
        <div className="flex-1">
          <h3 className="font-semibold text-amber-800">Human Approval Required</h3>
          <p className="mt-1 text-sm text-amber-700">
            Refund of <span className="font-mono font-bold">${amount.toFixed(2)}</span> for order{" "}
            <span className="font-mono font-bold">{orderId}</span> exceeds $50 and needs an agent's approval.
          </p>
          <div className="mt-4 flex flex-col sm:flex-row gap-2 sm:gap-3">
            <button
              onClick={onApprove}
              className="flex-1 py-2 px-4 bg-green-600 hover:bg-green-700 text-white rounded-lg font-medium transition shadow"
            >
              Approve Refund
            </button>
            <button
              onClick={onReject}
              className="flex-1 py-2 px-4 bg-red-600 hover:bg-red-700 text-white rounded-lg font-medium transition shadow"
            >
              Reject
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
