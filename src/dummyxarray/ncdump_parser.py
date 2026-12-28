"""Parser for ncdump header output.

This module provides functionality to parse ncdump -h output and create
DummyDataset objects from NetCDF metadata.
"""

import re
from typing import Any, Dict, List, Optional


def parse_ncdump_header(header_text: str) -> Dict[str, Any]:
    """Parse ncdump header output into a structured dictionary.

    Parameters
    ----------
    header_text : str
        Output from `ncdump -h filename.nc`

    Returns
    -------
    dict
        Structured metadata with keys:
        - 'dimensions': dict of dimension names to sizes
        - 'variables': dict of variable definitions
        - 'global_attrs': dict of global attributes

    Examples
    --------
    >>> header = '''
    ... netcdf example {
    ... dimensions:
    ...     time = 10 ;
    ...     lat = 64 ;
    ... variables:
    ...     double time(time) ;
    ...         time:units = "days since 2000-01-01" ;
    ... }
    ... '''
    >>> metadata = parse_ncdump_header(header)
    >>> metadata['dimensions']
    {'time': 10, 'lat': 64}
    """
    metadata = {"dimensions": {}, "variables": {}, "global_attrs": {}}

    # Parse dimensions
    dims_section = _extract_section(header_text, "dimensions:")
    if dims_section:
        metadata["dimensions"] = _parse_dimensions(dims_section)

    # Parse variables
    vars_section = _extract_section(header_text, "variables:")
    if vars_section:
        metadata["variables"] = _parse_variables(vars_section)

    # Parse global attributes
    global_attrs = _parse_global_attributes(header_text)
    if global_attrs:
        metadata["global_attrs"] = global_attrs

    return metadata


def _extract_section(text: str, section_name: str) -> Optional[str]:
    """Extract a section from ncdump output."""
    pattern = rf"{re.escape(section_name)}(.*?)(?=\n\w+:|// global attributes:|$)"
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1).strip() if match else None


def _parse_dimensions(dims_text: str) -> Dict[str, Optional[int]]:
    """Parse dimensions section.

    Examples:
        time = UNLIMITED ; // (12 currently)
        lat = 64 ;
        lon = 128 ;
    """
    dimensions = {}

    for line in dims_text.split("\n"):
        line = line.strip()
        if not line or line.startswith("//"):
            continue

        # Match: name = size ; or name = UNLIMITED ;
        match = re.match(rf"({_NAME})\s*=\s*(\w+)", line)
        if match:
            name, size = match.groups()
            name = _unescape(name)
            if size == "UNLIMITED":
                # Try to extract current size from comment
                current_match = re.search(r"//.*\((\d+)\s+currently\)", line)
                dimensions[name] = int(current_match.group(1)) if current_match else None
            else:
                dimensions[name] = int(size)

    return dimensions


_QUOTED = r'"(?:\\.|[^"\\])*"'
# a name as ncdump writes it: special characters have a backslash in front
_NAME = r"(?:\\.|[^\s\\():;=,\"])+"

# netCDF type -> numpy dtype
_DTYPES = {
    "byte": "int8",
    "char": "S1",
    "short": "int16",
    "int": "int32",
    "long": "int32",
    "int64": "int64",
    "ubyte": "uint8",
    "ushort": "uint16",
    "uint": "uint32",
    "uint64": "uint64",
    "float": "float32",
    "real": "float32",
    "double": "float64",
    "string": "str",
}


def _statements(text: str) -> List[str]:
    """Split at each ``;``, but not inside quotes, and leave out comments."""
    text = re.sub(rf"({_QUOTED})|//[^\n]*", lambda m: m.group(1) or "", text)
    parts = re.findall(rf'(?:{_QUOTED}|[^;"])+', text)
    return [part.strip() for part in parts if part.strip()]


def _unescape(text: str) -> str:
    """Resolve the backslashes that ncdump writes."""
    special = {"n": "\n", "t": "\t", "r": "\r"}
    return re.sub(r"\\(.)", lambda m: special.get(m.group(1), m.group(1)), text)


def _parse_attribute(statement: str):
    """Return ``(variable, attribute, value)``, or None if it is not an attribute.

    The variable is ``""`` for a global attribute.
    """
    match = re.fullmatch(rf"(?:(\w+)\s+)?({_NAME})?:({_NAME})\s*=\s*(.+)", statement, re.DOTALL)
    if not match:
        return None
    dtype, var_name, attr_name, value = match.groups()
    if dtype == "string":
        texts = [_unescape(t[1:-1]) for t in re.findall(_QUOTED, value)]
        value = texts[0] if len(texts) == 1 else texts
    else:
        value = _parse_attribute_value(value)
    return _unescape(var_name or ""), _unescape(attr_name), value


def _parse_variables(vars_text: str) -> Dict[str, Dict[str, Any]]:
    """Parse variables section.

    Examples:
        double time(time) ;
            time:units = "days since 2000-01-01" ;
            time:calendar = "gregorian" ;
        double height ;
        float temperature(time, lat, lon) ;
            temperature:_FillValue = 1.e+20f ;
    """
    variables = {}

    for statement in _statements(vars_text):
        attribute = _parse_attribute(statement)
        if attribute:
            var_name, attr_name, value = attribute
            if var_name in variables:
                variables[var_name]["attrs"][attr_name] = value
            continue
        # Variable declaration: type name(dims), or type name for a scalar
        match = re.fullmatch(rf"(\w+)\s+({_NAME})\s*(?:\((.*)\))?", statement, re.DOTALL)
        if match:
            dtype, name, dims = match.groups()
            dims = [_unescape(d.strip()) for d in (dims or "").split(",") if d.strip()]
            variables[_unescape(name)] = {"dims": dims, "dtype": dtype, "attrs": {}}

    return variables


def _parse_global_attributes(text: str) -> Dict[str, Any]:
    """Parse global attributes section.

    Examples:
        // global attributes:
                :Conventions = "CF-1.8" ;
                :title = "Example Data" ;
    """
    # Find global attributes section
    match = re.search(r"// global attributes:(.*?)(?=\n\}|\ndata:|\ngroup:|$)", text, re.DOTALL)
    if not match:
        return {}
    attributes = [_parse_attribute(s) for s in _statements(match.group(1))]
    return {name: value for var, name, value in filter(None, attributes) if not var}


def _parse_attribute_value(value_str: str) -> Any:
    """Parse attribute value from string.

    Handles:
    - Quoted strings: "value", also over several lines
    - Numbers: 1.5, 42, with the type behind them: 1.e+20f, 3s
    - Arrays: 1.0, 2.0, 3.0
    """
    value_str = value_str.strip()

    # ncdump breaks a long text after each newline: "one\\n", "two"
    if value_str.startswith('"'):
        return "".join(_unescape(t[1:-1]) for t in re.findall(_QUOTED, value_str))

    # Array (contains comma)
    if "," in value_str:
        return [_parse_single_value(p) for p in value_str.split(",")]

    # Single value
    return _parse_single_value(value_str)


def _parse_single_value(value_str: str) -> Any:
    """Parse a single value (number or string)."""
    value_str = value_str.strip()

    match = re.fullmatch(r"([+-]?\d+)(?:u?(?:b|s|l|ll)|u)?", value_str, re.IGNORECASE)
    if match:
        return int(match.group(1))

    # Try float, also 1.e+20f, NaNf and Infinityf
    for text in (value_str, re.sub(r"[fF]$", "", value_str)):
        try:
            return float(text)
        except ValueError:
            pass

    # Return as string
    return value_str


def _encoding(dtype: str) -> Dict[str, str]:
    """Return the encoding for a netCDF type, empty for a user-defined one."""
    return {"dtype": _DTYPES[dtype]} if dtype in _DTYPES else {}


def from_ncdump_header(header_text: str, record_history: bool = True):
    """Create a DummyDataset from ncdump header output.

    Parameters
    ----------
    header_text : str
        Output from `ncdump -h filename.nc`
    record_history : bool, optional
        Whether to record construction history (default: True)

    Returns
    -------
    DummyDataset
        Dataset constructed from the header metadata

    Examples
    --------
    >>> header = open('header.txt').read()
    >>> ds = from_ncdump_header(header)
    >>> print(ds.dims)
    >>> print(ds.coords.keys())

    Notes
    -----
    This function parses the output of `ncdump -h` and creates a DummyDataset
    with the same structure. Data arrays are not populated - use
    `populate_with_random_data()` if you need sample data.

    The parser handles:
    - Dimensions (including UNLIMITED)
    - Variables with dimensions, attributes and data type (kept in ``encoding``)
    - Global attributes
    - Scalar variables
    """
    # Import here to avoid circular dependency
    from dummyxarray import DummyDataset

    # Parse the header
    metadata = parse_ncdump_header(header_text)

    # Create dataset
    ds = DummyDataset(_record_history=record_history)

    # Add global attributes
    if metadata["global_attrs"]:
        ds.assign_attrs(**metadata["global_attrs"])

    # Add dimensions
    for dim_name, dim_size in metadata["dimensions"].items():
        if dim_size is not None:
            ds.add_dim(dim_name, dim_size)

    # Separate coordinates from variables
    # A variable is a coordinate if it has the same name as its only dimension
    coords = {}
    variables = {}

    for var_name, var_info in metadata["variables"].items():
        if len(var_info["dims"]) == 1 and var_info["dims"][0] == var_name:
            coords[var_name] = var_info
        else:
            variables[var_name] = var_info

    # Add coordinates
    for coord_name, coord_info in coords.items():
        ds.add_coord(
            coord_name,
            dims=coord_info["dims"],
            attrs=coord_info["attrs"],
            encoding=_encoding(coord_info["dtype"]),
        )

    # Add variables
    for var_name, var_info in variables.items():
        ds.add_variable(
            var_name,
            dims=var_info["dims"],
            attrs=var_info["attrs"],
            encoding=_encoding(var_info["dtype"]),
        )

    return ds
