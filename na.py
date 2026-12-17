import bpy
from .node_imp import NodeLib
from bpy.app.handlers import persistent


class Node_Info(bpy.types.PropertyGroup):
    is_noise_node: bpy.props.BoolProperty(default=False)
    bl_idname: bpy.props.StringProperty()
    dimension: bpy.props.StringProperty()
    ng_name: bpy.props.StringProperty()

def check_mat_nodes(mat):
    '''Check if material has a valid node tree'''
    return mat and getattr(mat, "node_tree", None) and hasattr(mat.node_tree, "nodes") and mat.node_tree.nodes


def get_all_node_trees():
    """Collect all unique editable (non-linked) node trees in the current blend data."""
    trees = set()
    for ng in bpy.data.node_groups:
        if ng and ng.library is None and hasattr(ng, 'nodes'):
            trees.add(ng)
    for mat in bpy.data.materials:
        if mat and mat.library is None and check_mat_nodes(mat):
            trees.add(mat.node_tree)
    for world in bpy.data.worlds:
        if world and world.library is None and getattr(world, 'node_tree', None) and hasattr(world.node_tree, 'nodes'):
            trees.add(world.node_tree)
    for light in bpy.data.lights:
        if light and light.library is None and getattr(light, 'node_tree', None) and hasattr(light.node_tree, 'nodes'):
            trees.add(light.node_tree)
    for scene in bpy.data.scenes:
        if scene and scene.library is None and getattr(scene, 'node_tree', None) and hasattr(scene.node_tree, 'nodes'):
            trees.add(scene.node_tree)
    return trees


@persistent
def convert_to_nodegroup(dummy=None):
    geometrynodes, shadernodes = NodeLib.get_node_sets()
    shader_nodes = {node.__name__ for node in shadernodes}
    geometry_nodes = {node.__name__ for node in geometrynodes}
    visited = set()

    for tree in get_all_node_trees():
        target_nodes = geometry_nodes if tree.type == 'GEOMETRY' else shader_nodes
        search_noise_nodes(tree, target_nodes, visited)


def search_noise_nodes(node_tree, node_list, visited=None):
    if not node_tree or not hasattr(node_tree, 'nodes') or not node_tree.nodes:
        return
    if visited is None:
        visited = set()
    if node_tree in visited:
        return
    visited.add(node_tree)

    for node in list(node_tree.nodes):
        if node.type == 'GROUP':
            if node.node_tree and hasattr(node.node_tree, 'nodes'):
                search_noise_nodes(node.node_tree, node_list, visited)
        elif node.bl_idname in node_list:
            process_node(node_tree, node)


def search_noise_group(node_tree, nds: list, type: str = 'SHADER', visited=None):
    if not node_tree or not hasattr(node_tree, 'nodes') or not node_tree.nodes:
        return
    if visited is None:
        visited = set()
    if node_tree in visited:
        return
    visited.add(node_tree)

    for node in list(node_tree.nodes):
        if node.type == 'GROUP':
            if hasattr(node, 'Node_Info') and node.Node_Info.is_noise_node:
                itm = process_node_group(node_tree, node)
                if itm:
                    nds.append(itm)
            elif node.node_tree and hasattr(node.node_tree, 'nodes'):
                search_noise_group(node.node_tree, nds, type, visited)


@persistent
def convert_to_node(dummy=None):
    nds = []
    visited = set()
    for tree in get_all_node_trees():
        tree_type = 'GEOMETRY' if tree.type == 'GEOMETRY' else 'SHADER'
        search_noise_group(tree, nds, tree_type, visited)


@persistent
def check_linked_nodes(dummy=None):
    """Check nodes when data is linked or appended."""
    visited = set()
    for tree in get_all_node_trees():
        tree_type = 'GEOMETRY' if tree.type == 'GEOMETRY' else 'SHADER'
        for node in list(tree.nodes):
            if node.type == 'GROUP':
                if hasattr(node, 'Node_Info') and node.Node_Info.is_noise_node:
                    process_node_group(tree, node)
                elif node.node_tree and hasattr(node.node_tree, 'nodes'):
                    search_noise_group(node.node_tree, [], tree_type, visited)


# noise node to node group
def process_node(node_tree, node):
    try:
        # Determine if this is a shader or geometry node tree
        group_type = "ShaderNodeGroup" if node_tree.type == 'SHADER' else "GeometryNodeGroup"
        new_node = node_tree.nodes.new(group_type)
        new_node.node_tree = node.node_tree
        new_node.parent = node.parent
        temp_name = node.name
        new_node.label = node.label
        new_node.location = node.location
        if not hasattr(new_node, 'Node_Info'):
            return

        new_node.Node_Info.is_noise_node = True
        new_node.Node_Info.bl_idname = node.bl_idname
        if node.node_tree:
            new_node.Node_Info.ng_name = node.node_tree.name

        if hasattr(node, 'dimension'):
            new_node.Node_Info.dimension = node.dimension

        for input in node.inputs:
            new_input = new_node.inputs.get(input.name)
            if new_input:
                try:
                    new_input.default_value = input.default_value
                except Exception:
                    pass
                if input.is_linked and input.links:
                    link_out = input.links[0].from_socket
                    try:
                        node_tree.links.new(link_out, new_input)
                    except Exception:
                        pass

        for output in node.outputs:
            new_output = new_node.outputs.get(output.name)
            if new_output and output.is_linked and output.links:
                for link in output.links:
                    if hasattr(link, 'to_socket'):
                        link_in = link.to_socket
                        try:
                            node_tree.links.new(new_output, link_in)
                        except Exception:
                            pass

        node_tree.nodes.remove(node)
        new_node.name = temp_name

    except Exception as e:
        print(f"Error processing node {node.name}: {str(e)}")


# node group to noise node
def process_node_group(node_tree, node):
    from .nodes.utils import Node
    try:
        if not hasattr(node, 'Node_Info'):
            return None

        # Reuse the group's existing node_tree during init() to avoid rebuilding it from scratch
        Node._reuse_nodetree = node.node_tree
        try:
            new_node = node_tree.nodes.new(node.Node_Info.bl_idname)
        finally:
            Node._reuse_nodetree = None
        new_node.parent = node.parent
        new_node.location = node.location
        temp_name = node.name
        new_node.label = node.label
        ng_name = node.Node_Info.ng_name
        if hasattr(new_node, 'dimension') and node.Node_Info.dimension:
            new_node.dimension = node.Node_Info.dimension

        for input in node.inputs:
            new_input = new_node.inputs.get(input.name)
            if new_input:
                try:
                    new_input.default_value = input.default_value
                except Exception:
                    pass
                if input.is_linked and input.links:
                    link_out = input.links[0].from_socket
                    try:
                        node_tree.links.new(link_out, new_input)
                    except Exception:
                        pass

        for output in node.outputs:
            new_output = new_node.outputs.get(output.name)
            if new_output and output.is_linked and output.links:
                for link in output.links:
                    if hasattr(link, 'to_socket'):
                        link_in = link.to_socket
                        try:
                            node_tree.links.new(new_output, link_in)
                        except Exception:
                            pass
        node_tree.nodes.remove(node)
        new_node.name = temp_name
        return (new_node.node_tree, ng_name) if hasattr(new_node, 'node_tree') else None

    except Exception as e:
        print(f"Error processing node group {node.name}: {str(e)}")
        return None

def replace_legacy_node(node_tree, node , shadernode_id):
    new_node = node_tree.nodes.new(shadernode_id)
    new_node.location = node.location
    new_node.label = node.label
    temp_name = node.name  # Preserve name directly

    # Copy inputs
    for input in node.inputs:
        new_input = new_node.inputs.get(input.name)
        if new_input:
            new_input.default_value = input.default_value
            if input.is_linked and input.links:
                link_out = input.links[0].from_socket
                node_tree.links.new(link_out, new_input)

    # Copy outputs
    for output in node.outputs:
        new_output = new_node.outputs.get(output.name)
        if new_output and output.is_linked and output.links:
            for link in output.links:
                    link_in = link.to_socket
                    node_tree.links.new(new_output, link_in)

    node_tree.nodes.remove(node)
    new_node.name = temp_name

def handle_legacy_nodes():
    from .nodes.utils import ShaderNode
    _, shadernodes = NodeLib.get_node_sets()
    dynamic_classes = []
    # Register dynamic classes
    for shadernode in shadernodes:
        # Define default methods if not present in original node
        def default_init(self, context):
            pass

        def default_createNodetree(self, name):
            node_tree = bpy.data.node_groups.new(name, 'ShaderNodeTree')
            return node_tree

        # Get init and createNodetree methods from original node, or use defaults
        init_method = getattr(shadernode, 'init', default_init)
        createNodetree_method = getattr(
            shadernode, 'createNodetree', default_createNodetree)

        # Create dynamic class inheriting from ShaderNode
        class_dict = {
            'bl_idname': shadernode.bl_label,
            'bl_label': shadernode.bl_label,
            'init': init_method,
            'createNodetree': createNodetree_method
        }
        DynamicSubClass = type(shadernode.bl_label, (ShaderNode,), class_dict)

        
        bpy.utils.register_class(DynamicSubClass)
        dynamic_classes.append(DynamicSubClass)

    # Process materials
    for mat in bpy.data.materials:
        if check_mat_nodes(mat):
            for node in mat.node_tree.nodes:
                for shadernode in shadernodes:
                    if node.bl_idname == shadernode.bl_label or node.bl_idname == "NodeUndefined":
                        replace_legacy_node(
                            mat.node_tree, node, shadernode.__name__)
                        break

    # Unregister dynamic classes
    for _class in dynamic_classes:
        bpy.utils.unregister_class(_class)


def ng_register():
    # Register the Node_Info class and attach it to both ShaderNodeGroup and GeometryNodeGroup
    if not hasattr(bpy.types.ShaderNodeGroup, 'Node_Info'):
        bpy.utils.register_class(Node_Info)
        bpy.types.ShaderNodeGroup.Node_Info = bpy.props.PointerProperty(
            type=Node_Info)
        bpy.types.GeometryNodeGroup.Node_Info = bpy.props.PointerProperty(
            type=Node_Info)

    # Register handlers
    if convert_to_nodegroup not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(convert_to_nodegroup)
    if convert_to_node not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(convert_to_node)
    if convert_to_node not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(convert_to_node)
    if bpy.app.version >= (4, 3, 0):
        if check_linked_nodes not in bpy.app.handlers.blend_import_post:
            bpy.app.handlers.blend_import_post.append(check_linked_nodes)

    # Register timer for initial conversion
    if not bpy.app.timers.is_registered(convert_to_node):
        bpy.app.timers.register(convert_to_node, first_interval=0.1)


def ng_unregister():
    # Run conversion before unregistering
    convert_to_nodegroup()

    # Clean up handlers
    if convert_to_nodegroup in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(convert_to_nodegroup)
    if convert_to_node in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.remove(convert_to_node)
    if convert_to_node in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(convert_to_node)
    if bpy.app.version >= (4, 3, 0):
        if check_linked_nodes in bpy.app.handlers.blend_import_post:
            bpy.app.handlers.blend_import_post.remove(check_linked_nodes)
    if bpy.app.timers.is_registered(convert_to_node):
        bpy.app.timers.unregister(convert_to_node)

    # Note: We deliberately do NOT unregister Node_Info here
    # This ensures properties persist in the .blend file
