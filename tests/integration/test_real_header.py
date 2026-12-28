"""From the header of a real file to a test file, and back."""

import copy
import pickle

import numpy as np
import pytest
import xarray as xr

from dummyxarray import DummyDataset, from_ncdump_header

# shortened from a CMIP6 file of MPI-ESM1-2-LR
HEADER = r"""netcdf tas_Amon {
dimensions:
	time = UNLIMITED ; // (3 currently)
	lat = 4 ;
	bnds = 2 ;
variables:
	double time(time) ;
		time:bounds = "time_bnds" ;
		time:units = "days since 1850-1-1 00:00:00" ;
	double time_bnds(time, bnds) ;
	double lat(lat) ;
		lat:units = "degrees_north" ;
	double height ;
		height:units = "m" ;
	short pr-flag(time) ;
		pr-flag:flag_values = 1s, 2s ;
	char label(bnds) ;
	string name(bnds) ;
		string name:options = "a; b", "c" ;
	float tas(time, lat) ;
		tas:comment = "near-surface (usually, 2 meter); see \'height\'" ;
		tas:units = "K" ;
		tas:_FillValue = 1.e+20f ;

// global attributes:
		:Conventions = "CF-1.7 CMIP-6.2" ;
		:branch_time_in_child = 0. ;
		:realization_index = 1 ;
		:source = "MPI-ESM1.2-LR (2017): \n",
			"aerosol: none // prescribed\n",
			"atmos: ECHAM6.3 (T63; 47 levels)" ;
}
"""


@pytest.fixture
def ds():
    return from_ncdump_header(HEADER)


def test_attributes(ds):
    assert ds.variables["tas"].attrs == {
        "comment": "near-surface (usually, 2 meter); see 'height'",
        "units": "K",
        "_FillValue": 1e20,
    }
    assert ds.variables["pr-flag"].attrs == {"flag_values": [1, 2]}
    assert ds.variables["name"].attrs == {"options": ["a; b", "c"]}
    assert ds.attrs == {
        "Conventions": "CF-1.7 CMIP-6.2",
        "branch_time_in_child": 0.0,
        "realization_index": 1,
        "source": "MPI-ESM1.2-LR (2017): \naerosol: none // prescribed\n"
        "atmos: ECHAM6.3 (T63; 47 levels)",
    }


def test_write_a_test_file(ds, tmp_path):
    ds.populate_with_random_data(seed=1)
    path = tmp_path / "test.nc"
    ds.to_xarray().to_netcdf(path)
    with xr.open_dataset(path, decode_cf=False) as raw:
        types = {name: var.dtype for name, var in raw.variables.items()}
        assert types["tas"] == "float32"
        assert types["time"] == "float64"
        assert types["pr-flag"] == "int16"
        assert raw["height"].shape == ()
        assert raw["tas"].shape == (3, 4)
    with xr.open_dataset(path) as decoded:
        assert decoded.time.values[1] == np.datetime64("1850-01-02")
        assert list(decoded["name"].values) == ["text", "text"]


def test_yaml_keeps_everything(ds, tmp_path):
    ds.variables["tas"].encoding["chunks"] = (1, 4)
    ds.variables["tas"].encoding["fill"] = np.float32(1)
    ds.save_yaml(tmp_path / "spec.yaml")
    assert DummyDataset.load_yaml(tmp_path / "spec.yaml").to_dict() == ds.to_dict()
    ds.to_json()


def test_yaml_of_an_xarray_dataset(tmp_path):
    source = xr.Dataset({"t": ("x", np.arange(3.0))})
    source.t.encoding = {"dtype": np.dtype("float32"), "chunks": (2,)}
    ds = DummyDataset.from_xarray(source)
    ds.save_yaml(tmp_path / "spec.yaml")
    loaded = DummyDataset.load_yaml(tmp_path / "spec.yaml")
    assert loaded.variables["t"].encoding == {"dtype": "float32", "chunks": (2,)}


def test_copy_and_pickle(ds):
    assert copy.deepcopy(ds).to_dict() == ds.to_dict()
    assert pickle.loads(pickle.dumps(ds)).to_dict() == ds.to_dict()


def test_replay_without_the_data():
    ds = DummyDataset()
    ds.add_dim("x", 2)
    ds.set_global_attrs(title="t")
    ds.add_variable("v", ["x"], data=np.arange(2))
    replayed = DummyDataset.replay_history(ds.get_history())
    assert replayed.dims == {"x": 2}
    assert replayed.attrs == {"title": "t"}
    assert replayed.variables["v"].data is None


@pytest.mark.parametrize(
    "name, units, axis",
    [
        ("lat", "", "Y"),
        ("lon_2", "", "X"),
        ("plev19", "", "Z"),
        ("x", "", "X"),
        ("ice_category", "", None),
        ("kind", "", None),
        ("temperature_class", "", None),
        ("longwave", "", None),
        ("rain", "mm", None),
        ("bottom", "m", "Z"),
    ],
)
def test_axis_from_the_name(name, units, axis):
    ds = DummyDataset()
    ds.add_dim(name, 2)
    ds.add_coord(name, [name], {"units": units})
    assert ds.infer_axis().get(name) == axis
