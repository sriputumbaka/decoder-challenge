"""Build an ONNX model in memory, without the `onnx` package, which the worker image does not have.

`onnxruntime` reads a model as a protobuf message, and `protobuf` is in the image because `onnxruntime` needs it.
So this module declares the few ONNX messages a small network uses, with the field names and numbers of the public
schema, https://github.com/onnx/onnx/blob/main/onnx/onnx.proto, and `protobuf` writes the bytes.

Copy this file into your entry. It covers any operator with one output and float32 or int64 weights: attention,
convolutions and message passing as well as plain layers. The operators and their attributes are listed at
https://onnx.ai/onnx/operators/.
"""

import numpy as np
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

# message: {field: (number, type)}. A type that ends in * is a repeated field.
SCHEMA = {
    "Model": {"ir_version": (1, "int64"), "graph": (7, "Graph"), "opset_import": (8, "Opset*")},
    "Opset": {"domain": (1, "string"), "version": (2, "int64")},
    "Graph": {"node": (1, "Node*"), "name": (2, "string"), "initializer": (5, "Tensor*"),
              "input": (11, "ValueInfo*"), "output": (12, "ValueInfo*")},
    "Node": {"input": (1, "string*"), "output": (2, "string*"), "name": (3, "string"), "op_type": (4, "string"),
             "attribute": (5, "Attribute*")},
    "Attribute": {"name": (1, "string"), "f": (2, "float"), "i": (3, "int64"), "s": (4, "bytes"),
                  "floats": (7, "float*"), "ints": (8, "int64*"), "type": (20, "int32")},
    "Tensor": {"dims": (1, "int64*"), "data_type": (2, "int32"), "name": (8, "string"), "raw_data": (9, "bytes")},
    "ValueInfo": {"name": (1, "string"), "type": (2, "Type")},
    "Type": {"tensor_type": (1, "TensorType")},
    "TensorType": {"elem_type": (1, "int32"), "shape": (2, "Shape")},
    "Shape": {"dim": (1, "Dim*")},
    "Dim": {"dim_value": (1, "int64"), "dim_param": (2, "string")},
}
FLOAT, INT64 = 1, 7  # TensorProto.DataType
OPSET, IR_VERSION = 17, 8


def _messages():
    field = descriptor_pb2.FieldDescriptorProto
    file = descriptor_pb2.FileDescriptorProto(name="mini_onnx.proto", package="mini_onnx")
    for name, fields in SCHEMA.items():
        message = file.message_type.add(name=name)
        for key, (number, kind) in fields.items():
            base = kind.rstrip("*")
            f = message.field.add(name=key, number=number,
                                  label=field.LABEL_REPEATED if kind.endswith("*") else field.LABEL_OPTIONAL)
            if base in SCHEMA:
                f.type, f.type_name = field.TYPE_MESSAGE, f".mini_onnx.{base}"
            else:
                f.type = getattr(field, f"TYPE_{base.upper()}")
    pool = descriptor_pool.DescriptorPool()
    pool.Add(file)
    return {n: message_factory.GetMessageClass(pool.FindMessageTypeByName(f"mini_onnx.{n}")) for n in SCHEMA}


ONNX = _messages()


def _attribute(name, value):
    """An operator's attribute: an int, a float, a string, or a list of ints or of floats."""
    if isinstance(value, str):
        return {"name": name, "type": 3, "s": value.encode()}
    if isinstance(value, (list, tuple)):
        whole = all(isinstance(v, int) for v in value)
        return {"name": name, "type": 7 if whole else 6, "ints" if whole else "floats": value}
    return {"name": name, "type": 2, "i": value} if isinstance(value, int) else {"name": name, "type": 1, "f": value}


def _tensor(name, w):
    """Integer arrays become int64, which shapes and indices need, and all others float32."""
    kind, dtype = (INT64, "<i8") if np.asarray(w).dtype.kind in "iu" else (FLOAT, "<f4")
    w = np.asarray(w, dtype)
    return {"name": name, "dims": w.shape, "data_type": kind, "raw_data": w.tobytes()}


def model(nodes, weights, inputs, outputs):
    """The bytes of a network with float32 inputs and outputs.

    nodes: (op_type, input names, output name) in order, with a dict of the operator's attributes as a fourth item
    where it needs any. weights: {name: array}. An integer array is stored as int64, so cast integer weights that
    enter a float sum to float first. inputs and outputs: {name: shape}, where a string in a shape is a dimension
    that may vary, such as the number of shots."""
    def info(name, shape):
        dims = [{"dim_param": d} if isinstance(d, str) else {"dim_value": d} for d in shape]
        return {"name": name, "type": {"tensor_type": {"elem_type": FLOAT, "shape": {"dim": dims}}}}

    graph = {
        "name": "network",
        "node": [{"op_type": op, "input": ins, "output": [out],
                  "attribute": [_attribute(*a) for attributes in rest for a in attributes.items()]}
                 for op, ins, out, *rest in nodes],
        "initializer": [_tensor(*w) for w in weights.items()],
        "input": [info(*i) for i in inputs.items()],
        "output": [info(*o) for o in outputs.items()],
    }
    return ONNX["Model"](ir_version=IR_VERSION, opset_import=[{"version": OPSET}], graph=graph).SerializeToString()
