import { testParametersInitialValues, testParametersValidationSchema } from './schema';

// yup 1 changed one thing in this schema: mixed() no longer accepts null. The type is optional
// and starts as null (no type picked), so that must stay valid.
const valid = { ...testParametersInitialValues, parameter_name: 'pH', unit: 'pH', NDWQS_standard: '6.5-8.5' };

test('a parameter without a type is valid', async () => {
    await expect(testParametersValidationSchema.isValid({ ...valid, types: null })).resolves.toBe(true);
});

test('a parameter with a type is valid', async () => {
    await expect(testParametersValidationSchema.isValid({ ...valid, types: { label: 'Physical', value: 'physical' } })).resolves.toBe(true);
});

test('name and unit are required', async () => {
    const result = testParametersValidationSchema.validate(
        { ...testParametersInitialValues, parameter_name: undefined, unit: undefined },
        { abortEarly: false },
    );
    await expect(result).rejects.toMatchObject({ errors: ['Parameter name is required', 'Unit is required'] });
});
