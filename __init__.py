"""ComfyUI Easy Lens: turn what a workflow makes into a real Snapchat lens (unofficial, built on Snap's Easy Lens CLI)."""
from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

WEB_DIRECTORY = "./web"
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]

from . import portal
NODE_CLASS_MAPPINGS.update(portal.NODE_CLASS_MAPPINGS)
NODE_DISPLAY_NAME_MAPPINGS.update(portal.NODE_DISPLAY_NAME_MAPPINGS)
from . import signal_nodes
NODE_CLASS_MAPPINGS.update(signal_nodes.NODE_CLASS_MAPPINGS)
NODE_DISPLAY_NAME_MAPPINGS.update(signal_nodes.NODE_DISPLAY_NAME_MAPPINGS)
from . import pop_nodes
NODE_CLASS_MAPPINGS.update(pop_nodes.NODE_CLASS_MAPPINGS)
NODE_DISPLAY_NAME_MAPPINGS.update(pop_nodes.NODE_DISPLAY_NAME_MAPPINGS)
from . import frame_nodes
NODE_CLASS_MAPPINGS.update(frame_nodes.NODE_CLASS_MAPPINGS)
NODE_DISPLAY_NAME_MAPPINGS.update(frame_nodes.NODE_DISPLAY_NAME_MAPPINGS)
from . import drift
NODE_CLASS_MAPPINGS.update(drift.NODE_CLASS_MAPPINGS)
NODE_DISPLAY_NAME_MAPPINGS.update(drift.NODE_DISPLAY_NAME_MAPPINGS)
from .spatial import Spatial
NODE_CLASS_MAPPINGS['EasyLensSpatialSketch']=Spatial
NODE_DISPLAY_NAME_MAPPINGS['EasyLensSpatialSketch']='Easy Lens • SPECS Sketch'
