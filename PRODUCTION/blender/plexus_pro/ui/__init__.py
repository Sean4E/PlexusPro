# PlexusPro UI Module

from .panels import (
    PLEXUS_PT_Main,
    PLEXUS_PT_Source,
    PLEXUS_PT_Connections,
    PLEXUS_PT_Points,
    PLEXUS_PT_Lines,
    PLEXUS_PT_Triangles,
    PLEXUS_PT_Effectors,
    PLEXUS_PT_Morph,
    PLEXUS_PT_Edit,
    PLEXUS_PT_WebSync,
    PLEXUS_PT_Presets,
)

from .operators import (
    PLEXUS_OT_Generate,
    PLEXUS_OT_StartServer,
    PLEXUS_OT_StopServer,
    PLEXUS_OT_EditPoints,
    PLEXUS_OT_ResetPoints,
    PLEXUS_OT_CaptureStart,
    PLEXUS_OT_CaptureEnd,
    PLEXUS_OT_AddEffector,
    PLEXUS_OT_RemoveEffector,
    PLEXUS_OT_SavePreset,
    PLEXUS_OT_LoadPreset,
    PLEXUS_OT_DeletePreset,
)

panels = [
    PLEXUS_PT_Main,
    PLEXUS_PT_Source,
    PLEXUS_PT_Connections,
    PLEXUS_PT_Points,
    PLEXUS_PT_Lines,
    PLEXUS_PT_Triangles,
    PLEXUS_PT_Effectors,
    PLEXUS_PT_Morph,
    PLEXUS_PT_Edit,
    PLEXUS_PT_WebSync,
    PLEXUS_PT_Presets,
]

operators = [
    PLEXUS_OT_Generate,
    PLEXUS_OT_StartServer,
    PLEXUS_OT_StopServer,
    PLEXUS_OT_EditPoints,
    PLEXUS_OT_ResetPoints,
    PLEXUS_OT_CaptureStart,
    PLEXUS_OT_CaptureEnd,
    PLEXUS_OT_AddEffector,
    PLEXUS_OT_RemoveEffector,
    PLEXUS_OT_SavePreset,
    PLEXUS_OT_LoadPreset,
    PLEXUS_OT_DeletePreset,
]

__all__ = ['panels', 'operators']
