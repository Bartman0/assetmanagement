import * as yup from 'yup'


export const testParametersInitialValues = {
    parameter_name: "",
    unit: "", 
    types: null as null | OptionType,
    NDWQS_standard: "",
};

export const testParametersValidationSchema = yup.object({
    parameter_name: yup.mixed().required("Parameter name is required"),
    unit: yup.mixed().required("Unit is required"), 
    // Optional, and null until a type is picked. yup 0.32's mixed() accepted null; yup 1 needs
    // nullable() for that.
    types: yup.mixed().nullable(),
    NDWQS_standard: yup.string(),
})