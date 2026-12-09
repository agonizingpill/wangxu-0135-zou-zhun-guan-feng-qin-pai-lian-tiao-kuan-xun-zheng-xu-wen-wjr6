"""Operating permissions and route names for the service."""
from domain import rehearsal_notices, permission_leases, organ_clauses, questions, quote_cards

ALL = ('admin', 'operator', 'viewer')
TEAM = ('admin', 'operator')
ADMIN = ('admin',)

OPERATIONS = {
    'register-notice': (rehearsal_notices.register, ADMIN),
    'revise-notice': (rehearsal_notices.revise, ADMIN),
    'withdraw-notice': (rehearsal_notices.withdraw, ADMIN),
    'browse-notice': (rehearsal_notices.browse, ADMIN),
    'revisions-notice': (rehearsal_notices.revisions, ADMIN),
    'get-notice': (rehearsal_notices.current, ADMIN),
    'notice-status': (rehearsal_notices.evaluate, ALL),
    'register-access-lease': (permission_leases.register, ADMIN),
    'revise-access-lease': (permission_leases.revise, ADMIN),
    'withdraw-access-lease': (permission_leases.withdraw, ADMIN),
    'browse-access-lease': (permission_leases.browse, ADMIN),
    'revisions-access-lease': (permission_leases.revisions, ADMIN),
    'get-access-lease': (permission_leases.current, ADMIN),
    'permission-at-minute': (permission_leases.evaluate, ALL),
    'register-clause': (organ_clauses.register, ADMIN),
    'revise-clause': (organ_clauses.revise, ADMIN),
    'withdraw-clause': (organ_clauses.withdraw, ADMIN),
    'browse-clause': (organ_clauses.browse, ADMIN),
    'revisions-clause': (organ_clauses.revisions, ADMIN),
    'get-clause': (organ_clauses.current, ADMIN),
    'find-rehearsal-clause': (organ_clauses.evaluate, ALL),
    'register-question': (questions.register, ADMIN),
    'revise-question': (questions.revise, ADMIN),
    'withdraw-question': (questions.withdraw, ADMIN),
    'browse-question': (questions.browse, ADMIN),
    'revisions-question': (questions.revisions, ADMIN),
    'get-question': (questions.current, ADMIN),
    'follow-rehearsal-question': (questions.evaluate, ALL),
    'register-quote-card': (quote_cards.register, ADMIN),
    'revise-quote-card': (quote_cards.revise, ADMIN),
    'withdraw-quote-card': (quote_cards.withdraw, ADMIN),
    'browse-quote-card': (quote_cards.browse, ADMIN),
    'revisions-quote-card': (quote_cards.revisions, ADMIN),
    'get-quote-card': (quote_cards.current, ADMIN),
    'revalidate-quote-card': (quote_cards.evaluate, ALL),
}

# Mutable evidence, revocations and revisions must be checked on every request.
NO_REPLAY = frozenset(OPERATIONS)
