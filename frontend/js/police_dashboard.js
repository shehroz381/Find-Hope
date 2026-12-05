// ==========================================================================
// Police Dashboard Javascript
// ==========================================================================

function openVerifyModal(matchId, personName, similarityPercent) {
    document.getElementById('modalMatchId').value = matchId;
    document.getElementById('modalMatchPersonName').textContent = personName;
    document.getElementById('modalMatchScore').textContent = similarityPercent;
    document.getElementById('verifyNotes').value = '';

    const modal = new bootstrap.Modal(document.getElementById('verifyMatchModal'));
    modal.show();
}

async function submitMatchDecision(action) {
    const matchId = document.getElementById('modalMatchId').value;
    const notes = document.getElementById('verifyNotes').value;

    try {
        const res = await fetch(`/api/police/matches/${matchId}/verify`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ action: action, notes: notes })
        });
        const data = await res.json();
        if (data.success) {
            location.reload();
        } else {
            alert('Error: ' + data.message);
        }
    } catch (e) {
        alert('Network or server error while updating match status: ' + e);
    }
}

async function updateCaseStatus(caseId, newStatus) {
    if (!confirm(`Are you sure you want to change this case status to '${newStatus}'?`)) return;

    try {
        const res = await fetch(`/api/police/cases/${caseId}/status`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: newStatus })
        });
        const data = await res.json();
        if (data.success) {
            location.reload();
        } else {
            alert('Failed to update status: ' + data.message);
        }
    } catch (err) {
        alert('Communication error: ' + err);
    }
}
