"""Transport-independent application functions.

Git-centric operations return algebraic result values instead of throwing.
"""

from .access import (
    AccessSnapshot,
    Role,
    User,
    add_user,
    assign_role,
    change_role_metadata,
    change_user_public_key,
    create_role,
    delete_role,
    delete_user,
    get_access,
    list_roles,
    list_users,
    unassign_role,
)
from .consensus import Finalization, defer_finalization, finalize
from .initialization import initialize_gc, is_gc_initialized
from .issues import (
    Issue,
    IssueDetails,
    add_issue_comment,
    create_issue,
    delete_issue_comment,
    list_issue_comments,
    list_issues,
    show_issue,
    update_issue,
    update_issue_comment,
)
from .nodes import (
    Node,
    add_node,
    change_node_url,
    configure_ipfs,
    ipfs_index,
    list_nodes,
    remove_node,
)
from .pull_requests import (
    Comment,
    FileChange,
    PullRequest,
    PullRequestDetails,
    add_comment,
    create_pull_request,
    delete_comment,
    list_comments,
    list_pull_requests,
    merge_pull_request,
    read_pr_diff,
    show_pull_request,
    update_comment,
    update_pull_request,
)
from .repository import RepositoryContext, get_repository
from .result import Failure, FailureReason, Result, Success
from .rules import Rule, RuleSnapshot, change_rule, list_rules

__all__ = [
    "Rule",
    "RuleSnapshot",
    "change_rule",
    "list_rules",
    "change_role_metadata",
    "delete_user",
    "change_user_public_key",
    "change_node_url",
    "remove_node",
    "AccessSnapshot",
    "get_access",
    "Role",
    "User",
    "add_user",
    "list_users",
    "create_role",
    "list_roles",
    "delete_role",
    "assign_role",
    "unassign_role",
    "Finalization",
    "defer_finalization",
    "finalize",
    "Node",
    "add_node",
    "list_nodes",
    "configure_ipfs",
    "ipfs_index",
    "RepositoryContext",
    "get_repository",
    "Issue",
    "IssueDetails",
    "create_issue",
    "update_issue",
    "list_issues",
    "show_issue",
    "add_issue_comment",
    "update_issue_comment",
    "delete_issue_comment",
    "list_issue_comments",
    "Comment",
    "FileChange",
    "PullRequest",
    "PullRequestDetails",
    "show_pull_request",
    "read_pr_diff",
    "add_comment",
    "create_pull_request",
    "delete_comment",
    "update_comment",
    "list_comments",
    "list_pull_requests",
    "merge_pull_request",
    "update_pull_request",
    "Failure",
    "FailureReason",
    "Result",
    "Success",
    "greet",
    "initialize_gc",
    "is_gc_initialized",
]


def greet(name: str = "world") -> str:
    """Return a greeting; reject empty names consistently across interfaces."""
    name = name.strip()
    if not name:
        raise ValueError("Name must not be blank")
    return f"Hello, {name}!"
