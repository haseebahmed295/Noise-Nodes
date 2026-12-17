import bpy


class Node:
    # Temporary reference used during node-group -> noise-node conversion to avoid rebuilding trees
    _reuse_nodetree = None

    dimension: bpy.props.EnumProperty(
        name="Dimension",
        items=[
            ("1D", "1D", "Use the scalar value W as input"),
            (
                "2D",
                "2D",
                "Use the 2D vector (X,Y) as input. The Z component is ignored",
            ),
            ("3D", "3D", "Use the 3D vector (X,Y,Z) as input"),
            ("4D", "4D", "Use the 4D vector (X,Y,Z,W) as input"),
        ],
        update=lambda self, context: self.update_dim(context),
        default="3D",
        description="Number of dimension to output noise for",
    )

    def update_dim(self, context):
        """Update function that runs when dimension changes"""
        if not self.node_tree:
            return

        # Update noise-related nodes
        for node in self.node_tree.nodes:
            if node.type == "TEX_NOISE":
                node.noise_dimensions = self.dimension
            elif node.type == "TEX_VORONOI":
                node.voronoi_dimensions = self.dimension

        # Show/hide Vector input
        vector = self.inputs.get("Vector")
        if vector:
            vector.hide = self.dimension == "1D"
        w = self.inputs.get("W")
        if w:
            w.hide = not (self.dimension in ["1D", "4D"])
            

    def draw_buttons(self, context, layout):
        if self.bl_label not in ["Pixelator" , "Hex Noise"]:
            layout.prop(self, "dimension", text="")

    def createNodetree(self, name):
        pass

    def getNodetree(self, name):
        if Node._reuse_nodetree is not None:
            self.node_tree = Node._reuse_nodetree
            return

        existing = bpy.data.node_groups.get(name)
        if existing is None:
            self.createNodetree(name)
            existing = bpy.data.node_groups.get(name)
        self.node_tree = existing

    def addSocket(self, is_output, sockettype, name):
        if is_output == True:
            socket = self.node_tree.interface.new_socket(
                name, in_out="OUTPUT", socket_type=sockettype
            )
        else:
            socket = self.node_tree.interface.new_socket(
                name, in_out="INPUT", socket_type=sockettype
            )

        return socket

    def addNode(self, nodetype, attrs):
        node = self.node_tree.nodes.new(nodetype)
        for attr in attrs:
            self.value_set(node, attr, attrs[attr])
        return node

    def getNode(self, nodename):
        if self.node_tree.nodes.find(nodename) > -1:
            return self.node_tree.nodes[nodename]
        return None

    def innerLink(self, socketin, socketout):
        SI = self.node_tree.path_resolve(socketin)
        SO = self.node_tree.path_resolve(socketout)
        self.node_tree.links.new(SI, SO)

    def value_set(self, obj, path, value):
        if "." in path:
            path_prop, path_attr = path.rsplit(".", 1)
            prop = obj.path_resolve(path_prop)
        else:
            prop = obj
            path_attr = path
        setattr(prop, path_attr, value)

    def free(self):
        if self.node_tree and self.node_tree.users == 1:
            bpy.data.node_groups.remove(self.node_tree, do_unlink=True)


class ShaderNode(Node, bpy.types.ShaderNodeCustomGroup):
    pass


class GeometryNode(Node, bpy.types.GeometryNodeCustomGroup):
    pass
