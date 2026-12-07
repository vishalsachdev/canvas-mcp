"""Tool modules for Canvas MCP server."""

from .accessibility import register_accessibility_tools
from .admin_tools import register_admin_tools
from .assignments import (
    register_educator_assignment_tools,
    register_shared_assignment_tools,
)
from .code_execution import register_code_execution_tools
from .content_migrations import register_content_migration_tools
from .courses import (
    register_course_tools,
    register_educator_course_tools,
    register_shared_content_tools,
)
from .discovery import register_discovery_tools
from .discussions import (
    register_educator_discussion_tools,
    register_shared_discussion_tools,
)
from .enrollment import register_enrollment_tools
from .files import register_educator_file_tools, register_shared_file_tools
from .group_creation import register_group_creation_tools
from .media_gallery import register_media_gallery_tools
from .messaging import (
    register_educator_messaging_tools,
    register_shared_messaging_tools,
)
from .modules import register_educator_module_tools, register_shared_module_tools
from .pages import register_educator_page_crud_tools, register_page_tools
from .peer_review_comments import register_peer_review_comment_tools
from .peer_reviews import register_peer_review_tools
from .rubrics import register_rubric_tools
from .self_identity import register_self_identity_tools
from .student_calendar import register_student_calendar_tools
from .student_feed import register_student_feed_tools
from .student_grades import register_student_grade_tools
from .student_groups import register_student_group_tools
from .student_messaging import register_student_messaging_tools
from .student_planner import register_student_planner_tools
from .student_quizzes import register_student_quiz_tools
from .student_tools import register_student_tools
from .student_write import register_student_write_tools

__all__ = [
    'register_accessibility_tools',
    'register_admin_tools',
    'register_code_execution_tools',
    'register_content_migration_tools',
    'register_course_tools',
    'register_discovery_tools',
    'register_enrollment_tools',
    'register_group_creation_tools',
    'register_media_gallery_tools',
    'register_educator_assignment_tools',
    'register_educator_course_tools',
    'register_educator_discussion_tools',
    'register_educator_file_tools',
    'register_educator_messaging_tools',
    'register_educator_module_tools',
    'register_educator_page_crud_tools',
    'register_page_tools',
    'register_peer_review_comment_tools',
    'register_peer_review_tools',
    'register_rubric_tools',
    'register_self_identity_tools',
    'register_shared_assignment_tools',
    'register_shared_content_tools',
    'register_shared_discussion_tools',
    'register_shared_file_tools',
    'register_shared_messaging_tools',
    'register_shared_module_tools',
    'register_student_feed_tools',
    'register_student_group_tools',
    'register_student_grade_tools',
    'register_student_quiz_tools',
    'register_student_calendar_tools',
    'register_student_messaging_tools',
    'register_student_planner_tools',
    'register_student_tools',
    'register_student_write_tools',
]
