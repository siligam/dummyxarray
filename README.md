# dummyxarray

[![CI](https://github.com/siligam/dummyxarray/workflows/CI/badge.svg)](https://github.com/siligam/dummyxarray/actions)
[![Python Version](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> **This project is archived.** I no longer work on it. The code works with xarray 2026.12 and zarr 3.5, and stays here in
> case a part of it is useful. See [Looking back](#looking-back) for what I would keep and what I would use instead.

**A lightweight xarray-like object for building dataset metadata specifications.**

Define your dataset structure, metadata, and encoding before creating the actual data arrays.
Perfect for planning datasets, generating templates, and ensuring CF compliance.

## Features

- 📋 **Metadata-first design** - Define structure before data
- 🔄 **xarray compatibility** - Convert to/from xarray.Dataset
- ✅ **CF compliance** - Community standards via cf_xarray integration
- 📥 **ncdump import** - Create from `ncdump -h` output
- 📂 **Multi-file support** - Track and query multiple NetCDF files
- 📊 **Smart data generation** - Populate with realistic random data
- 📝 **History tracking** - Record and replay all operations
- 💾 **Multiple formats** - Export to YAML, JSON, Zarr, NetCDF
- 🗂️ **Intake catalogs** - Export and import Intake catalog YAML files
- 🎯 **Validation** - Catch errors before expensive operations

## Installation

```bash
pip install git+https://github.com/siligam/dummyxarray.git
```

## Quick Start

```python
from dummyxarray import DummyDataset

# Create dataset structure
ds = DummyDataset()
ds.assign_attrs(Conventions="CF-1.8", title="My Dataset")

# Add dimensions and coordinates
ds.add_dim("time", 12)
ds.add_dim("lat", 180)
ds.add_dim("lon", 360)

ds.add_coord("time", dims=["time"], attrs={"units": "days since 2000-01-01"})
ds.add_coord("lat", dims=["lat"], attrs={"units": "degrees_north"})
ds.add_coord("lon", dims=["lon"], attrs={"units": "degrees_east"})

# Add variable with encoding
ds.add_variable(
    "temperature",
    dims=["time", "lat", "lon"],
    attrs={"standard_name": "air_temperature", "units": "K"},
    encoding={"dtype": "float32", "chunks": (6, 32, 64)}
)

# Infer CF axis attributes
ds.infer_axis()
ds.set_axis_attributes()

# Validate CF compliance
result = ds.validate_cf()

# Populate with realistic data
ds.populate_with_random_data(seed=42)

# Convert to xarray or export
xr_ds = ds.to_xarray()
ds.to_zarr("output.zarr")
ds.save_yaml("template.yaml")

# Export to Intake catalog
catalog_yaml = ds.to_intake_catalog(
    name="my_dataset", 
    description="My climate dataset",
    driver="zarr",
    data_path="data/my_dataset.zarr"
)
ds.save_intake_catalog("catalog.yaml", name="my_dataset")

# Import from Intake catalog
loaded_ds = DummyDataset.from_intake_catalog("catalog.yaml", "my_dataset")
```

## Looking back

The idea was to describe a dataset first (dimensions, attributes, data types, chunks), check it, and only then create the
data. I still like that idea. What I would do differently is keep it small: history, STAC, Intake and multi-file support
were added later, and other tools do most of that better.

**Worth keeping:** a test file from the header of a real one. `ncdump -h` is enough, the big file can stay where it is:

```python
from dummyxarray import from_ncdump_header

ds = from_ncdump_header(open("header.txt").read())
ds.populate_with_random_data(seed=42)
ds.to_xarray().to_netcdf("test.nc")
```

The code for it is in `ncdump_parser.py` and `data_generation.py`. The numbers are random: names, types, shapes and
attributes are right, but cell bounds and two-dimensional latitudes and longitudes make no sense.

**What I would use instead for the rest:**

- structure without data: xarray with dask arrays, or a [Zarr](https://zarr.dev/) store written with `compute=False`
- CF axes and names: [cf_xarray](https://cf-xarray.readthedocs.io/), and the
  [compliance checker](https://github.com/ioos/compliance-checker) for real checks. `validate_cf()` here only looks for
  missing attributes
- catalogs: [pystac](https://pystac.readthedocs.io/) and [Intake](https://intake.readthedocs.io/)

**Known limits:** the history only has what was done through the methods of the dataset. A direct change such as
`ds.attrs["x"] = 1` is not in it, so a replay can differ from the original.

## Use Cases

**Dataset Planning** - Define structure and metadata before generating data

**Template Generation** - Create reusable dataset specifications

**CF Compliance** - Ensure metadata follows CF conventions

**Testing** - Generate realistic test datasets quickly

**Documentation** - Export human-readable dataset specifications

**Data Cataloging** - Create Intake catalogs for dataset discovery and access

## Documentation

Full documentation is available at **https://siligam.github.io/dummyxarray/**

- **[Getting Started](docs/getting-started/quickstart.md)** - Quick start guide
- **[User Guide](docs/user-guide/basic-usage.md)** - Detailed usage examples
- **[API Reference](docs/api/dataset.md)** - Complete API documentation
- **[Examples](docs/examples.md)** - Working code examples
- **[CF Compliance](docs/user-guide/cf-compliance.md)** - CF convention support

## Development

```bash
# Run tests
pixi run test

# Format code
pixi run format

# Lint code
pixi run lint

# Run all checks
pixi run check
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines.

## License

MIT License - see [LICENSE](LICENSE) for details.
